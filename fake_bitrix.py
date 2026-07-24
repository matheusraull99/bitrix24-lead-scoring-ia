"""Bitrix24 FAKE em memoria — mesma interface publica do BitrixClient.

Permite rodar o pipeline inteiro (demo e testes) sem portal, sem rede e
sem credenciais. Os leads viram dicts num dicionario; a timeline vira uma
lista de comentarios.
"""

from __future__ import annotations

import copy

from bitrix import BitrixError


class FakeBitrix:
    def __init__(self, leads: list[dict] | None = None):
        self._leads: dict[str, dict] = {}
        self.timeline: list[dict] = []
        for lead in leads or []:
            self.adicionar_lead(lead)

    # ------------------------------------------------------------- fixtures
    def adicionar_lead(self, lead: dict) -> str:
        lead = copy.deepcopy(lead)
        lead_id = str(lead.get("ID") or len(self._leads) + 1)
        lead["ID"] = lead_id
        lead.setdefault("STATUS_ID", "NEW")
        self._leads[lead_id] = lead
        return lead_id

    # ------------------------------------ interface identica ao BitrixClient
    def lead_list(self, filtro: dict | None = None, select: list | None = None) -> list:
        filtro = filtro or {}
        resultado = []
        for lead in self._leads.values():
            if all(str(lead.get(campo)) == str(valor) for campo, valor in filtro.items()):
                resultado.append(copy.deepcopy(lead))
        return resultado

    def lead_get(self, lead_id) -> dict:
        lead = self._leads.get(str(lead_id))
        if lead is None:
            raise BitrixError(f"crm.lead.get: lead {lead_id} nao encontrado")
        return copy.deepcopy(lead)

    def lead_update(self, lead_id, campos: dict) -> bool:
        lead = self._leads.get(str(lead_id))
        if lead is None:
            raise BitrixError(f"crm.lead.update: lead {lead_id} nao encontrado")
        lead.update(copy.deepcopy(campos))
        return True

    def timeline_comment_add(self, lead_id, texto: str):
        if str(lead_id) not in self._leads:
            raise BitrixError(f"crm.timeline.comment.add: lead {lead_id} nao encontrado")
        registro = {"ENTITY_ID": str(lead_id), "COMMENT": texto}
        self.timeline.append(registro)
        return len(self.timeline)

    # ------------------------------------------------------------ utilidades
    def comentarios_do_lead(self, lead_id) -> list[str]:
        return [t["COMMENT"] for t in self.timeline if t["ENTITY_ID"] == str(lead_id)]

    def todos_os_leads(self) -> list[dict]:
        return [copy.deepcopy(l) for l in self._leads.values()]
