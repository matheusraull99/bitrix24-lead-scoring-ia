"""Demo de ponta a ponta com Bitrix24 FAKE em memoria.

Sem GEMINI_API_KEY: classificador mock por regras (offline total).
Com --real e chave disponivel: usa o Gemini de verdade (o CRM continua fake).

Uso:
    python demo.py                # pipeline completo com mock
    python demo.py --real         # 3 primeiros leads com o Gemini real
    python demo.py --real --limite 5
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from fake_bitrix import FakeBitrix
from fixtures import LEADS_DEMO
from llm import ClassificadorGemini, ClassificadorMock
from pipeline import ler_fila_revisao, processar_leads_novos

NOMES_ESTAGIO = {
    "NEW": "Novo",
    "CONVERTED": "Qualificado (handoff vendas)",
    "JUNK": "Lixo (spam)",
}


def _carregar_chave() -> str | None:
    """Procura GEMINI_API_KEY no ambiente e em .env conhecidos."""
    for env in (Path(__file__).parent / ".env", Path.home() / ".env"):
        if env.exists():
            load_dotenv(env, override=False)
    return os.getenv("GEMINI_API_KEY")


def main() -> int:
    parser = argparse.ArgumentParser(description="Demo do lead scoring com CRM fake")
    parser.add_argument("--real", action="store_true",
                        help="usa o Gemini real (requer GEMINI_API_KEY)")
    parser.add_argument("--limite", type=int, default=None,
                        help="processa no maximo N leads")
    args = parser.parse_args()

    if args.real:
        chave = _carregar_chave()
        if not chave:
            print("ERRO: --real exige GEMINI_API_KEY no ambiente ou .env")
            return 1
        classificador = ClassificadorGemini(chave)
        limite = args.limite or 3
        modo = "GEMINI REAL"
    else:
        classificador = ClassificadorMock()
        limite = args.limite
        modo = "MOCK POR REGRAS (sem chave, offline)"

    caminho_revisao = "demo_revisao.jsonl"
    Path(caminho_revisao).unlink(missing_ok=True)

    crm = FakeBitrix(LEADS_DEMO)
    print(f"=== DEMO bitrix24-lead-scoring-ia | classificador: {modo} ===\n")

    resultados = processar_leads_novos(crm, classificador, caminho_revisao, limite)

    # ---------------------------------------------------------------- tabela
    largura = 46
    print(f"{'LEAD':<{largura}} {'SCORE':>5}  {'INTENCAO':<9} {'ACAO':<10} ESTAGIO FINAL")
    print("-" * 100)
    placar = {"qualificar": 0, "revisar": 0, "descartar": 0, "aguardar": 0}
    for r in resultados:
        lead = crm.lead_get(r["lead_id"])
        c = r.get("classificacao")
        score = c["score"] if c else "-"
        intencao = c["intencao"] if c else "parse!"
        estagio = NOMES_ESTAGIO.get(lead["STATUS_ID"], lead["STATUS_ID"])
        titulo = (lead.get("TITLE") or "")[: largura - 1]
        print(f"{titulo:<{largura}} {score:>5}  {intencao:<9} {r['acao']:<10} {estagio}")
        placar[r["acao"]] = placar.get(r["acao"], 0) + 1

    # ---------------------------------------------------------------- placar
    fila = ler_fila_revisao(caminho_revisao)
    print("\n=== PLACAR FINAL ===")
    print(f"  Qualificados (-> CONVERTED): {placar['qualificar']}")
    print(f"  Fila de revisao humana:      {placar['revisar']} (em {caminho_revisao}, {len(fila)} registros)")
    print(f"  Spam descartado (-> JUNK):   {placar['descartar']}")
    print(f"  Aguardando nutricao:         {placar['aguardar']}")

    # ------------------------------------------------------------- CRM fake
    print("\n=== ESTADO DO CRM FAKE (cards movidos) ===")
    por_estagio: dict[str, list[str]] = {}
    for lead in crm.todos_os_leads():
        por_estagio.setdefault(lead["STATUS_ID"], []).append(
            f"#{lead['ID']} {lead.get('TITLE', '')} "
            f"[score={lead.get('UF_SCORE', '-')}, intencao={lead.get('UF_INTENCAO', '-')}]"
        )
    for estagio in ("CONVERTED", "NEW", "JUNK"):
        cards = por_estagio.pop(estagio, [])
        print(f"\n  [{NOMES_ESTAGIO.get(estagio, estagio)}] ({len(cards)})")
        for card in cards:
            print(f"    - {card}")
    for estagio, cards in por_estagio.items():
        print(f"\n  [{estagio}] ({len(cards)})")
        for card in cards:
            print(f"    - {card}")

    print(f"\n  Comentarios na timeline: {len(crm.timeline)}")
    if hasattr(classificador, "ultimo_modelo") and classificador.ultimo_modelo:
        print(f"  Modelo usado: {classificador.ultimo_modelo}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
