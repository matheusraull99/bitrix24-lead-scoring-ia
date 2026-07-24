"""Testes das regras de decisao por score/intencao."""

from decisao import decidir


def _classificacao(intencao="comercial", score=50, urgencia=3):
    return {"intencao": intencao, "urgencia": urgencia, "score": score,
            "resumo": "x", "proximo_passo": "y"}


def test_spam_vai_para_junk_independente_do_score():
    d = decidir(_classificacao(intencao="spam", score=99))
    assert d == {"acao": "descartar", "estagio": "JUNK", "fila_revisao": False}


def test_score_70_qualifica_para_converted():
    d = decidir(_classificacao(score=70))
    assert d["acao"] == "qualificar"
    assert d["estagio"] == "CONVERTED"
    assert d["fila_revisao"] is False


def test_score_40_a_69_vai_para_revisao_sem_mover_estagio():
    for score in (40, 55, 69):
        d = decidir(_classificacao(score=score))
        assert d["acao"] == "revisar"
        assert d["estagio"] is None
        assert d["fila_revisao"] is True


def test_score_baixo_aguarda_nutricao():
    d = decidir(_classificacao(score=39))
    assert d == {"acao": "aguardar", "estagio": None, "fila_revisao": False}


def test_suporte_com_score_alto_tambem_qualifica():
    # A regra e por score: um chamado de suporte de cliente estrategico
    # com score alto ainda merece atencao de vendas/CS.
    d = decidir(_classificacao(intencao="suporte", score=80))
    assert d["estagio"] == "CONVERTED"
