# bitrix24-lead-scoring-ia

Qualificação automática de leads do **Bitrix24** com LLM (**Gemini**): a cada lead novo,
a IA devolve intenção, urgência e um **score 0–100**; regras determinísticas gravam os
campos no CRM, comentam a timeline e **movem o card de estágio** — fechando o handoff
marketing → vendas sem toque humano nos casos óbvios, e com **fila de revisão humana**
nos casos duvidosos.

## Fluxo

```mermaid
flowchart LR
    A[Bitrix24\nlead novo] -->|webhook ONCRMLEADADD\nou polling NEW| B[FastAPI]
    B --> C[Contexto do lead\nnome + origem + mensagem]
    C --> D[Gemini\nJSON: intencao, urgencia,\nscore, resumo, proximo_passo]
    D --> E[Parse defensivo\ncerca markdown, enum, clamp]
    E --> F{Decisao por score}
    F -->|spam| G[Estagio JUNK]
    F -->|score >= 70| H[Estagio CONVERTED\nhandoff vendas]
    F -->|40 a 69| I[Fila de revisao humana\nrevisao.jsonl + GET /revisao]
    F -->|< 40| J[Aguarda nutricao]
    G & H & I --> K[UF_SCORE, UF_INTENCAO\n+ comentario na timeline]
```

## Por que parse defensivo e fila de revisão importam

- **LLM devolve quase-JSON.** Cercas de markdown, texto em volta, enums inventados
  ("vendas" em vez de "comercial"), score 250. O módulo `parsing.py` normaliza tudo
  isso (remove cerca, recorta o JSON, valida enum, aplica clamp em urgência/score).
  Se mesmo assim a resposta for inaproveitável, o lead **não é decidido no escuro**:
  vai para a fila de revisão com o motivo registrado.
- **IA dá a nota, código decide.** As faixas de score (`decisao.py`) são
  determinísticas e testadas — auditável e ajustável sem retreinar nada.
- **Fila de revisão (40–69)** é o que torna a automação confiável na prática: os
  casos ambíguos não viram nem falso qualificado nem lead perdido; um humano bate
  o martelo com o resumo da IA já pronto.

## Estrutura

| Arquivo | Papel |
|---|---|
| `app.py` | API FastAPI: `POST /webhook/bitrix`, `POST /polling/executar`, `GET /revisao` |
| `bitrix.py` | Cliente REST enxuto do Bitrix24 (requests + retry, sem libs de terceiros) |
| `llm.py` | Gemini via REST com fallback de modelos + classificador mock por regras |
| `parsing.py` | Parse defensivo da resposta do LLM |
| `decisao.py` | Regras de decisão por score/intenção |
| `pipeline.py` | Orquestra: lead → IA → parse → decisão → CRM → fila |
| `fake_bitrix.py` | Bitrix em memória (mesma interface do cliente real) |
| `demo.py` | Demo de ponta a ponta sem portal e sem chave |
| `tests/` | pytest do parser, das regras e do pipeline sobre o fake |

## Rodando a demo (sem portal, sem chave)

```bash
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python demo.py
```

A demo cria um CRM fake com 10 leads fictícios (pedidos comerciais urgentes, chamados
de suporte, spam e mensagens ambíguas), roda o pipeline inteiro com um classificador
por regras e imprime o placar final + o estado do "CRM" com os cards movidos.

Com uma chave do Gemini (`GEMINI_API_KEY` no ambiente ou em `.env`):

```bash
.venv\Scripts\python demo.py --real          # 3 leads com o LLM real (CRM segue fake)
```

Testes:

```bash
.venv\Scripts\python -m pytest -v
```

## Ligando num Bitrix24 real

1. **Webhook de entrada** (para o robô escrever no CRM): no portal, em
   *Aplicativos de mercado → Desenvolvedor → Outro → Webhook de entrada*, gere uma URL
   com permissão **CRM (crm)**. Coloque em `.env`:
   ```
   BITRIX_WEBHOOK_URL=https://SEU_PORTAL.bitrix24.com.br/rest/USUARIO/TOKEN/
   GEMINI_API_KEY=sua_chave
   ```
2. **Campos customizados**: crie nos Leads dois campos (*CRM → Configurações → Campos
   personalizados*): `UF_SCORE` (número) e `UF_INTENCAO` (texto/lista). Se o portal
   gerar nomes com prefixo (ex.: `UF_CRM_...`), ajuste as constantes em `pipeline.py`.
3. **Webhook de saída** (para o Bitrix avisar do lead novo): registre o evento
   **ONCRMLEADADD** apontando para `https://SEU_SERVIDOR/webhook/bitrix`.
   O Bitrix envia `data[FIELDS][ID]` em form-urlencoded; o endpoint busca o lead
   fresco via `crm.lead.get` antes de qualquer ação.
4. Suba a API:
   ```bash
   .venv\Scripts\uvicorn app:app --host 0.0.0.0 --port 8000
   ```
5. Sem webhook de saída (firewall etc.), use o modo polling agendado:
   `POST /polling/executar` varre os leads em `NEW` e processa todos.

A fila de revisão fica em `revisao.jsonl` e é exposta em `GET /revisao` para o time
de pré-vendas trabalhar os casos de score intermediário.

## Estágios usados

- `CONVERTED` — lead qualificado (score ≥ 70), pronto para vendas.
- `JUNK` — spam.
- Score 40–69 mantém o estágio e entra na fila de revisão.
- Score < 40 mantém o estágio (nutrição de marketing).

Os limiares estão em `decisao.py` (`LIMIAR_QUALIFICADO`, `LIMIAR_REVISAO`) e os IDs de
estágio são os padrões do funil de leads do Bitrix24 — troque pelos do seu funil se
usar estágios customizados.
