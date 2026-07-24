"""Testes do Bitrix fake e do pipeline rodando em cima dele."""

import pytest

from bitrix import BitrixError
from fake_bitrix import FakeBitrix
from llm import ClassificadorMock
from pipeline import ler_fila_revisao, processar_lead

LEAD_COMERCIAL = {
    "ID": "1", "TITLE": "Orcamento urgente", "NAME": "Ana",
    "SOURCE_ID": "WEBFORM",
    "COMMENTS": "Preciso de orcamento urgente para contratar hoje.",
}
LEAD_SPAM = {
    "ID": "2", "TITLE": "Promo", "SOURCE_ID": "EMAIL",
    "COMMENTS": "GANHE dinheiro, clique aqui http://x.example",
}
LEAD_AMBIGUO = {
    "ID": "3", "TITLE": "Contato", "SOURCE_ID": "CALL",
    "COMMENTS": "Ola, tudo bem?",
}


def test_lead_list_filtra_por_status():
    crm = FakeBitrix([LEAD_COMERCIAL, LEAD_SPAM])
    crm.lead_update("2", {"STATUS_ID": "JUNK"})
    novos = crm.lead_list(filtro={"STATUS_ID": "NEW"})
    assert [l["ID"] for l in novos] == ["1"]


def test_lead_get_devolve_copia_isolada():
    crm = FakeBitrix([LEAD_COMERCIAL])
    lead = crm.lead_get("1")
    lead["TITLE"] = "mutado"
    assert crm.lead_get("1")["TITLE"] == "Orcamento urgente"


def test_lead_get_inexistente_levanta_erro():
    with pytest.raises(BitrixError):
        FakeBitrix().lead_get("999")


def test_update_e_timeline():
    crm = FakeBitrix([LEAD_COMERCIAL])
    crm.lead_update("1", {"UF_SCORE": 88})
    crm.timeline_comment_add("1", "oi")
    assert crm.lead_get("1")["UF_SCORE"] == 88
    assert crm.comentarios_do_lead("1") == ["oi"]


def test_pipeline_qualifica_lead_comercial_urgente(tmp_path):
    crm = FakeBitrix([LEAD_COMERCIAL])
    r = processar_lead("1", crm, ClassificadorMock(), str(tmp_path / "rev.jsonl"))
    lead = crm.lead_get("1")
    assert r["acao"] == "qualificar"
    assert lead["STATUS_ID"] == "CONVERTED"
    assert lead["UF_INTENCAO"] == "comercial"
    assert lead["UF_SCORE"] >= 70
    assert any("[IA]" in c for c in crm.comentarios_do_lead("1"))


def test_pipeline_move_spam_para_junk(tmp_path):
    crm = FakeBitrix([LEAD_SPAM])
    r = processar_lead("2", crm, ClassificadorMock(), str(tmp_path / "rev.jsonl"))
    assert r["acao"] == "descartar"
    assert crm.lead_get("2")["STATUS_ID"] == "JUNK"


def test_pipeline_ambiguo_vai_para_fila_de_revisao(tmp_path):
    caminho = str(tmp_path / "rev.jsonl")
    crm = FakeBitrix([LEAD_AMBIGUO])
    r = processar_lead("3", crm, ClassificadorMock(), caminho)
    fila = ler_fila_revisao(caminho)
    assert r["acao"] == "revisar"
    assert crm.lead_get("3")["STATUS_ID"] == "NEW"  # estagio nao muda
    assert len(fila) == 1 and fila[0]["lead_id"] == "3"


def test_pipeline_resposta_invalida_cai_em_revisao(tmp_path):
    class ClassificadorQuebrado:
        def classificar(self, contexto):
            return "nao sei classificar isso"

    caminho = str(tmp_path / "rev.jsonl")
    crm = FakeBitrix([LEAD_COMERCIAL])
    r = processar_lead("1", crm, ClassificadorQuebrado(), caminho)
    assert r["acao"] == "revisar"
    assert "parse_falhou" in ler_fila_revisao(caminho)[0]["motivo"]
    assert crm.lead_get("1")["STATUS_ID"] == "NEW"  # nada foi movido no escuro
