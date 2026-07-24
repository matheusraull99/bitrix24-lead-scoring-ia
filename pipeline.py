"""Pipeline de qualificacao: lead -> contexto -> IA -> parse -> decisao -> CRM.

Funciona identico com o BitrixClient real ou com o FakeBitrix — a unica
diferenca e quem esta do outro lado da interface.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from decisao import decidir
from parsing import RespostaInvalida, parse_classificacao

CAMPO_SCORE = "UF_SCORE"
CAMPO_INTENCAO = "UF_INTENCAO"
ARQUIVO_REVISAO_PADRAO = "revisao.jsonl"


def montar_contexto(lead: dict) -> str:
    """Resume o lead nos campos que importam para a classificacao."""
    nome = " ".join(
        p for p in (lead.get("NAME"), lead.get("LAST_NAME")) if p
    ) or lead.get("TITLE") or "(sem nome)"
    partes = [
        f"Nome: {nome}",
        f"Titulo do lead: {lead.get('TITLE', '(sem titulo)')}",
        f"Origem: {lead.get('SOURCE_ID', 'desconhecida')}",
        f"Mensagem: {lead.get('COMMENTS', '(sem mensagem)')}",
    ]
    return "\n".join(partes)


def _registrar_revisao(caminho: str, registro: dict) -> None:
    with Path(caminho).open("a", encoding="utf-8") as arq:
        arq.write(json.dumps(registro, ensure_ascii=False) + "\n")


def ler_fila_revisao(caminho: str = ARQUIVO_REVISAO_PADRAO) -> list[dict]:
    arquivo = Path(caminho)
    if not arquivo.exists():
        return []
    return [
        json.loads(linha)
        for linha in arquivo.read_text(encoding="utf-8").splitlines()
        if linha.strip()
    ]


def processar_lead(
    lead_id,
    crm,
    classificador,
    caminho_revisao: str = ARQUIVO_REVISAO_PADRAO,
) -> dict:
    """Processa UM lead de ponta a ponta e devolve o resultado consolidado."""
    lead = crm.lead_get(lead_id)
    contexto = montar_contexto(lead)

    resposta_bruta = classificador.classificar(contexto)
    try:
        classificacao = parse_classificacao(resposta_bruta)
    except RespostaInvalida as exc:
        # Resposta inaproveitavel NUNCA decide sozinha: vai para humano.
        registro = {
            "lead_id": str(lead_id),
            "titulo": lead.get("TITLE"),
            "motivo": f"parse_falhou: {exc}",
            "resposta_bruta": resposta_bruta[:300],
            "quando": datetime.now(timezone.utc).isoformat(),
        }
        _registrar_revisao(caminho_revisao, registro)
        crm.timeline_comment_add(
            lead_id,
            "[IA] Resposta do modelo invalida — lead enviado para revisao humana.",
        )
        return {"lead_id": str(lead_id), "acao": "revisar", "classificacao": None,
                "erro_parse": str(exc)}

    dec = decidir(classificacao)

    # 1) campos customizados
    campos = {
        CAMPO_SCORE: classificacao["score"],
        CAMPO_INTENCAO: classificacao["intencao"],
    }
    # 2) movimento de estagio (quando ha)
    if dec["estagio"]:
        campos["STATUS_ID"] = dec["estagio"]
    crm.lead_update(lead_id, campos)

    # 3) comentario na timeline
    crm.timeline_comment_add(
        lead_id,
        (
            f"[IA] Score {classificacao['score']}/100 | "
            f"intencao: {classificacao['intencao']} | urgencia: {classificacao['urgencia']}/5\n"
            f"Resumo: {classificacao['resumo']}\n"
            f"Proximo passo: {classificacao['proximo_passo']}\n"
            f"Acao aplicada: {dec['acao']}"
            + (f" (estagio -> {dec['estagio']})" if dec["estagio"] else "")
        ),
    )

    # 4) fila de revisao humana
    if dec["fila_revisao"]:
        _registrar_revisao(
            caminho_revisao,
            {
                "lead_id": str(lead_id),
                "titulo": lead.get("TITLE"),
                "score": classificacao["score"],
                "intencao": classificacao["intencao"],
                "resumo": classificacao["resumo"],
                "quando": datetime.now(timezone.utc).isoformat(),
            },
        )

    return {"lead_id": str(lead_id), "acao": dec["acao"],
            "estagio": dec["estagio"], "classificacao": classificacao}


def processar_leads_novos(
    crm,
    classificador,
    caminho_revisao: str = ARQUIVO_REVISAO_PADRAO,
    limite: int | None = None,
) -> list[dict]:
    """Modo polling: pega todos os leads NEW e processa um a um."""
    novos = crm.lead_list(filtro={"STATUS_ID": "NEW"}, select=["ID"])
    if limite:
        novos = novos[:limite]
    return [
        processar_lead(lead["ID"], crm, classificador, caminho_revisao)
        for lead in novos
    ]
