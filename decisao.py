"""Regras de decisao: da classificacao da IA para a acao no CRM.

A IA da a nota; quem decide o que fazer com ela e codigo deterministico
e testavel. Faixas:

  spam            -> estagio JUNK (descarte)
  score >= 70     -> estagio CONVERTED (qualificado, handoff para vendas)
  40 <= score < 70-> fila de revisao humana (estagio nao muda)
  score < 40      -> aguarda nutricao (estagio nao muda)
"""

from __future__ import annotations

LIMIAR_QUALIFICADO = 70
LIMIAR_REVISAO = 40

ESTAGIO_QUALIFICADO = "CONVERTED"
ESTAGIO_SPAM = "JUNK"


def decidir(classificacao: dict) -> dict:
    """Retorna {acao, estagio (ou None = mantem), fila_revisao: bool}."""
    if classificacao["intencao"] == "spam":
        return {"acao": "descartar", "estagio": ESTAGIO_SPAM, "fila_revisao": False}

    score = classificacao["score"]
    if score >= LIMIAR_QUALIFICADO:
        return {"acao": "qualificar", "estagio": ESTAGIO_QUALIFICADO, "fila_revisao": False}
    if score >= LIMIAR_REVISAO:
        return {"acao": "revisar", "estagio": None, "fila_revisao": True}
    return {"acao": "aguardar", "estagio": None, "fila_revisao": False}
