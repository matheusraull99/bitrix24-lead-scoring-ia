"""Parse defensivo da resposta do LLM.

LLMs devolvem quase-JSON: cercas de markdown, texto antes/depois, enums
fora do dominio, numeros fora da faixa. Este modulo normaliza tudo isso
para um dict confiavel — ou levanta RespostaInvalida, que o pipeline trata
mandando o lead para revisao humana (nunca decide errado em silencio).
"""

from __future__ import annotations

import json
import re

INTENCOES_VALIDAS = {"comercial", "suporte", "spam"}


class RespostaInvalida(ValueError):
    """A resposta do LLM nao pode ser convertida numa classificacao segura."""


def _remover_cerca_markdown(texto: str) -> str:
    """Remove ```json ... ``` (ou ``` ... ```) que os modelos adoram colocar."""
    texto = texto.strip()
    cerca = re.match(r"^```[a-zA-Z]*\s*\n(.*?)\n?```\s*$", texto, re.DOTALL)
    return cerca.group(1).strip() if cerca else texto


def _extrair_json(texto: str) -> dict:
    """Tenta json.loads direto; senao, recorta do primeiro '{' ao ultimo '}'."""
    try:
        obj = json.loads(texto)
    except json.JSONDecodeError:
        inicio, fim = texto.find("{"), texto.rfind("}")
        if inicio == -1 or fim <= inicio:
            raise RespostaInvalida(f"nenhum JSON na resposta: {texto[:120]!r}")
        try:
            obj = json.loads(texto[inicio : fim + 1])
        except json.JSONDecodeError as exc:
            raise RespostaInvalida(f"JSON malformado: {exc}") from exc
    if not isinstance(obj, dict):
        raise RespostaInvalida(f"esperava objeto JSON, veio {type(obj).__name__}")
    return obj


def _inteiro_com_clamp(valor, minimo: int, maximo: int, campo: str) -> int:
    try:
        numero = int(float(valor))
    except (TypeError, ValueError):
        raise RespostaInvalida(f"campo '{campo}' nao e numerico: {valor!r}")
    return max(minimo, min(maximo, numero))


def parse_classificacao(texto: str) -> dict:
    """Converte a resposta bruta do LLM no dict canonico da classificacao.

    Retorna: {intencao, urgencia (1-5), score (0-100), resumo, proximo_passo}
    """
    if not texto or not texto.strip():
        raise RespostaInvalida("resposta vazia do LLM")

    obj = _extrair_json(_remover_cerca_markdown(texto))

    intencao = str(obj.get("intencao", "")).strip().lower()
    if intencao not in INTENCOES_VALIDAS:
        raise RespostaInvalida(
            f"intencao '{intencao}' fora do dominio {sorted(INTENCOES_VALIDAS)}"
        )

    return {
        "intencao": intencao,
        "urgencia": _inteiro_com_clamp(obj.get("urgencia"), 1, 5, "urgencia"),
        "score": _inteiro_com_clamp(obj.get("score"), 0, 100, "score"),
        "resumo": " ".join(str(obj.get("resumo", "")).split())[:200] or "(sem resumo)",
        "proximo_passo": " ".join(str(obj.get("proximo_passo", "")).split())[:200]
        or "(sem sugestao)",
    }
