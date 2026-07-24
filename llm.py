"""Classificadores de lead: Gemini via REST puro + mock por regras.

Ambos expoe a mesma interface: `classificar(contexto) -> str` (texto bruto,
que o pipeline passa pelo parse defensivo). Assim a demo sem chave exercita
exatamente o mesmo caminho da producao.
"""

from __future__ import annotations

import json
import re

import requests

# Ordem de tentativa: modelo principal e fallbacks em 429/404/5xx.
MODELOS_GEMINI = [
    "gemini-2.5-flash",
    "gemini-3-flash-preview",
    "gemini-3.1-flash-lite",
]

URL_GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"

PROMPT_CLASSIFICACAO = """Voce e um SDR senior qualificando leads de um CRM.
Analise o lead abaixo e responda APENAS com um JSON valido, sem markdown:

{{"intencao": "comercial|suporte|spam", "urgencia": 1-5, "score": 0-100,
"resumo": "uma linha", "proximo_passo": "acao objetiva para o time"}}

Criterios do score (0-100): clareza da dor, intencao de compra, urgencia,
aderencia ao perfil B2B. Spam/propaganda recebe score baixo e intencao "spam".
Pedidos de ajuda tecnica sao "suporte".

LEAD:
{contexto}
"""


class LLMIndisponivel(Exception):
    """Todos os modelos falharam (quota, rede, chave)."""


class ClassificadorGemini:
    def __init__(self, api_key: str, timeout: int = 60):
        if not api_key:
            raise ValueError("GEMINI_API_KEY vazia")
        self.api_key = api_key
        self.timeout = timeout
        self.ultimo_modelo: str | None = None

    def classificar(self, contexto: str) -> str:
        corpo = {
            "contents": [
                {"parts": [{"text": PROMPT_CLASSIFICACAO.format(contexto=contexto)}]}
            ],
            "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
        }
        falhas = []
        for modelo in MODELOS_GEMINI:
            try:
                resp = requests.post(
                    URL_GEMINI.format(modelo=modelo),
                    params={"key": self.api_key},
                    json=corpo,
                    timeout=self.timeout,
                )
            except requests.RequestException as exc:
                falhas.append(f"{modelo}: rede ({exc})")
                continue
            if resp.status_code == 429 or resp.status_code == 404 or resp.status_code >= 500:
                falhas.append(f"{modelo}: HTTP {resp.status_code}")
                continue  # fallback para o proximo modelo
            if resp.status_code != 200:
                raise LLMIndisponivel(f"{modelo}: HTTP {resp.status_code} - {resp.text[:200]}")
            try:
                texto = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            except (KeyError, IndexError, ValueError) as exc:
                falhas.append(f"{modelo}: resposta inesperada ({exc})")
                continue
            self.ultimo_modelo = modelo
            return texto
        raise LLMIndisponivel("; ".join(falhas))


class ClassificadorMock:
    """Classificador por regras para o modo demo (sem chave, sem rede).

    Devolve uma STRING JSON — as vezes com cerca de markdown de proposito —
    para que o parse defensivo seja exercitado igual em producao.
    """

    _SPAM = ("ganhe", "clique aqui", "renda extra", "bitcoin", "imperdivel",
             "premio", "gratis!!!", "http://")
    _SUPORTE = ("erro", "nao consigo", "problema", "suporte", "parou de funcionar",
                "duvida", "fatura", "bug", "travando")
    _COMERCIAL = ("orcamento", "proposta", "contratar", "comprar", "preco",
                  "demonstracao", "plano", "licenca", "migrar", "cotacao")
    _URGENTE = ("urgente", "hoje", "imediat", "amanha", "o quanto antes", "prazo")

    def __init__(self):
        self.ultimo_modelo = "mock-regras"
        self._contador = 0

    @staticmethod
    def _normalizar(texto: str) -> str:
        texto = texto.lower()
        trocas = {"á": "a", "à": "a", "ã": "a", "â": "a", "é": "e", "ê": "e",
                  "í": "i", "ó": "o", "ô": "o", "õ": "o", "ú": "u", "ü": "u",
                  "ç": "c"}
        for de, para in trocas.items():
            texto = texto.replace(de, para)
        return texto

    def classificar(self, contexto: str) -> str:
        t = self._normalizar(contexto)
        urgencia = 5 if any(p in t for p in self._URGENTE) else 2

        if any(p in t for p in self._SPAM):
            corpo = {"intencao": "spam", "urgencia": 1, "score": 5,
                     "resumo": "Mensagem promocional sem relacao com o negocio.",
                     "proximo_passo": "Descartar como lixo eletronico."}
        elif any(p in t for p in self._SUPORTE):
            corpo = {"intencao": "suporte", "urgencia": max(urgencia, 3),
                     "score": 45,
                     "resumo": "Cliente com duvida ou problema tecnico.",
                     "proximo_passo": "Encaminhar ao time de suporte."}
        elif any(p in t for p in self._COMERCIAL):
            corpo = {"intencao": "comercial", "urgencia": urgencia,
                     "score": 60 + urgencia * 7,
                     "resumo": "Interesse comercial explicito no produto.",
                     "proximo_passo": "Vendas deve contatar com proposta."}
        else:
            corpo = {"intencao": "comercial", "urgencia": 2, "score": 50,
                     "resumo": "Mensagem ambigua, intencao pouco clara.",
                     "proximo_passo": "Humano deve investigar o contexto."}

        # Alterna resposta limpa / com cerca de markdown p/ exercitar o parser.
        self._contador += 1
        bruto = json.dumps(corpo, ensure_ascii=False)
        if self._contador % 2 == 0:
            return f"```json\n{bruto}\n```"
        return bruto


def criar_classificador(api_key: str | None):
    """Fabrica: Gemini real se houver chave, senao mock por regras."""
    if api_key:
        return ClassificadorGemini(api_key)
    return ClassificadorMock()
