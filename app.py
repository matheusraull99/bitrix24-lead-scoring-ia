"""API FastAPI: webhook do Bitrix24 + polling + fila de revisao.

Endpoints:
  POST /webhook/bitrix   <- webhook de SAIDA do Bitrix24 (evento ONCRMLEADADD)
  POST /polling/executar <- processa todos os leads em NEW (modo alternativo)
  GET  /revisao          <- fila de revisao humana (leads score 40-69 e falhas de parse)
  GET  /saude            <- healthcheck

Configuracao via variaveis de ambiente (.env):
  BITRIX_WEBHOOK_URL  webhook de ENTRADA do portal (obrigatoria em producao)
  GEMINI_API_KEY      chave do Gemini (sem ela, usa o mock por regras)
  ARQUIVO_REVISAO     caminho do jsonl da fila (padrao: revisao.jsonl)
"""

from __future__ import annotations

import os

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request

from bitrix import BitrixClient
from llm import criar_classificador
from pipeline import ARQUIVO_REVISAO_PADRAO, ler_fila_revisao, processar_lead, processar_leads_novos

load_dotenv()

app = FastAPI(
    title="Bitrix24 Lead Scoring com IA",
    description="Qualificacao automatica de leads: score, intencao, estagio e fila de revisao.",
)


def _crm():
    url = os.getenv("BITRIX_WEBHOOK_URL", "")
    if not url:
        raise HTTPException(503, "BITRIX_WEBHOOK_URL nao configurada (use demo.py para o modo demo)")
    return BitrixClient(url)


def _classificador():
    return criar_classificador(os.getenv("GEMINI_API_KEY"))


def _caminho_revisao() -> str:
    return os.getenv("ARQUIVO_REVISAO", ARQUIVO_REVISAO_PADRAO)


@app.get("/saude")
def saude():
    return {"status": "ok"}


@app.post("/webhook/bitrix")
async def webhook_bitrix(request: Request):
    """Recebe o evento ONCRMLEADADD (form-urlencoded, padrao do Bitrix24)."""
    form = await request.form()
    evento = form.get("event", "")
    if evento.upper() != "ONCRMLEADADD":
        return {"ignorado": True, "evento": evento}
    lead_id = form.get("data[FIELDS][ID]")
    if not lead_id:
        raise HTTPException(400, "payload sem data[FIELDS][ID]")
    resultado = processar_lead(lead_id, _crm(), _classificador(), _caminho_revisao())
    return {"processado": True, **resultado}


@app.post("/polling/executar")
def polling(limite: int | None = None):
    """Alternativa sem webhook: varre os leads em NEW e processa todos."""
    resultados = processar_leads_novos(_crm(), _classificador(), _caminho_revisao(), limite)
    return {"processados": len(resultados), "resultados": resultados}


@app.get("/revisao")
def fila_revisao():
    """Leads aguardando decisao humana (score 40-69 ou resposta invalida da IA)."""
    fila = ler_fila_revisao(_caminho_revisao())
    return {"total": len(fila), "fila": fila}
