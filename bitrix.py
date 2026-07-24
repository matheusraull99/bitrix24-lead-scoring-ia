"""Cliente enxuto para a API REST do Bitrix24 (webhook de entrada).

Sem dependencias alem de `requests`. Cobre apenas o que o pipeline usa:
crm.lead.list / crm.lead.get / crm.lead.update / crm.timeline.comment.add,
tudo passando pelo metodo generico `call()` com retry simples.
"""

from __future__ import annotations

import time

import requests


class BitrixError(Exception):
    """Erro de comunicacao ou erro logico devolvido pela API do Bitrix24."""


class BitrixClient:
    """Fala com o portal via webhook de entrada (https://SEU_PORTAL/rest/USER/TOKEN/)."""

    STATUS_RETRY = {429, 500, 502, 503, 504}

    def __init__(self, webhook_url: str, timeout: int = 30, max_tentativas: int = 3):
        if not webhook_url:
            raise ValueError("webhook_url do Bitrix24 e obrigatoria")
        self.base = webhook_url.rstrip("/")
        self.timeout = timeout
        self.max_tentativas = max_tentativas

    # ------------------------------------------------------------------ core
    def call(self, metodo: str, params: dict | None = None):
        """POST em {base}/{metodo}.json com retry em 429/5xx e falha de rede."""
        ultima_falha = None
        for tentativa in range(1, self.max_tentativas + 1):
            try:
                resp = requests.post(
                    f"{self.base}/{metodo}.json",
                    json=params or {},
                    timeout=self.timeout,
                )
            except requests.RequestException as exc:
                ultima_falha = f"falha de rede: {exc}"
            else:
                if resp.status_code in self.STATUS_RETRY:
                    ultima_falha = f"HTTP {resp.status_code}"
                else:
                    dados = resp.json()
                    if "error" in dados:
                        raise BitrixError(
                            f"{metodo}: {dados.get('error')} - {dados.get('error_description')}"
                        )
                    return dados.get("result")
            if tentativa < self.max_tentativas:
                time.sleep(2 ** (tentativa - 1))  # 1s, 2s...
        raise BitrixError(f"{metodo}: esgotou {self.max_tentativas} tentativas ({ultima_falha})")

    # ----------------------------------------------------------------- leads
    def lead_list(self, filtro: dict | None = None, select: list | None = None) -> list:
        return self.call(
            "crm.lead.list",
            {"filter": filtro or {}, "select": select or ["*", "UF_*"]},
        ) or []

    def lead_get(self, lead_id) -> dict:
        return self.call("crm.lead.get", {"id": lead_id})

    def lead_update(self, lead_id, campos: dict) -> bool:
        return bool(self.call("crm.lead.update", {"id": lead_id, "fields": campos}))

    def timeline_comment_add(self, lead_id, texto: str):
        return self.call(
            "crm.timeline.comment.add",
            {"fields": {"ENTITY_ID": lead_id, "ENTITY_TYPE": "lead", "COMMENT": texto}},
        )
