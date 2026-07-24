"""Testes do parse defensivo da resposta do LLM."""

import pytest

from parsing import RespostaInvalida, parse_classificacao

RESPOSTA_OK = (
    '{"intencao": "comercial", "urgencia": 4, "score": 85, '
    '"resumo": "Quer orcamento", "proximo_passo": "Ligar hoje"}'
)


def test_json_limpo():
    c = parse_classificacao(RESPOSTA_OK)
    assert c == {
        "intencao": "comercial", "urgencia": 4, "score": 85,
        "resumo": "Quer orcamento", "proximo_passo": "Ligar hoje",
    }


def test_remove_cerca_markdown():
    c = parse_classificacao(f"```json\n{RESPOSTA_OK}\n```")
    assert c["score"] == 85


def test_extrai_json_no_meio_de_texto():
    c = parse_classificacao(f"Claro! Segue a analise:\n{RESPOSTA_OK}\nEspero ter ajudado.")
    assert c["intencao"] == "comercial"


def test_intencao_normalizada_para_minuscula():
    c = parse_classificacao(RESPOSTA_OK.replace("comercial", "  COMERCIAL "))
    assert c["intencao"] == "comercial"


def test_intencao_fora_do_dominio_levanta_erro():
    with pytest.raises(RespostaInvalida):
        parse_classificacao(RESPOSTA_OK.replace("comercial", "vendas"))


def test_score_acima_de_100_recebe_clamp():
    c = parse_classificacao(RESPOSTA_OK.replace('"score": 85', '"score": 250'))
    assert c["score"] == 100


def test_urgencia_fora_da_faixa_recebe_clamp():
    c = parse_classificacao(RESPOSTA_OK.replace('"urgencia": 4', '"urgencia": 0'))
    assert c["urgencia"] == 1
    c = parse_classificacao(RESPOSTA_OK.replace('"urgencia": 4', '"urgencia": 9'))
    assert c["urgencia"] == 5


def test_score_nao_numerico_levanta_erro():
    with pytest.raises(RespostaInvalida):
        parse_classificacao(RESPOSTA_OK.replace('"score": 85', '"score": "alto"'))


def test_resposta_vazia_levanta_erro():
    with pytest.raises(RespostaInvalida):
        parse_classificacao("   ")


def test_texto_sem_json_levanta_erro():
    with pytest.raises(RespostaInvalida):
        parse_classificacao("Desculpe, nao consigo analisar este lead.")
