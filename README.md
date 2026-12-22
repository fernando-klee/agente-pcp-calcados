# Agente de PCP para Fábrica de Calçados

Agente de IA com **tool calling** (LangChain + Chainlit) que analisa um banco SQLite de produção de uma fábrica de calçados: OPs, etapas de corte/costura/montagem/acabamento, apontamentos com refugo, paradas de máquina, BOM e materiais. Todas as consultas são **read-only**; propostas de sequenciamento saem como **sugestão para aprovação humana**.

```
Usuário (Chainlit ou CLI)
        │  pergunta em linguagem natural
        ▼
   Agente (LangChain create_agent + 8 ferramentas read-only)
        │  tool_calls
        ▼
   tools.py (SQLite read-only: URI mode=ro + bloqueio de não-SELECT)
        │  JSON {colunas, linhas} / agregados
        ▼
   Resposta em Markdown (com aviso de "proposta para aprovação humana")
```

## 🎯 O que resolve

Tarefas repetitivas de PCP — "quais OPs estão atrasadas?", "qual etapa é o gargalo?", "falta material?", "sugira a sequência de produção" — hoje são feitas manualmente no banco. O agente automatiza o fluxo: recebe o objetivo, chama ferramentas de agregação (`gargalos`, `oee_etapa`, `alertas_materiais`, `sugerir_sequenciamento`, `relatorio_producao`) e escreve um relatório com números reais, causas e recomendações.

O agente **não altera o banco** — a conexão é `mode=ro` e qualquer query que não comece com `SELECT` é bloqueada antes de tocar no SQLite. Sugestões de sequenciamento são propostas explícitas para aprovação humana.

## 🧱 Estrutura

```
agente-pcp-calcados/
├── scripts/
│   └── gerar_dados.py     # gera data/producao.db com dados sintéticos realistas
├── data/
│   └── producao.db        # banco SQLite (não versionado)
├── tests/
│   └── test_tools.py      # 6 testes pytest das ferramentas read-only
├── tools.py               # 8 ferramentas read-only (JSON)
├── agent.py               # agente LangChain (create_agent) com tool calling
├── app.py                 # chatbot Chainlit (5 starters, histórico por sessão)
├── main.py                # CLI: python main.py "pergunta" (opcional)
├── .chainlit/
│   └── config.toml        # nome, descrição, tema escuro
├── public/
│   └── custom.css         # ajustes visuais leves
├── requirements.txt
├── .env.example
├── .env                   # segredo (não versionado)
├── .gitignore
├── README.md
└── AGENTS.md
```

## 🗄️ Schema do banco (resumo)

| Tabela | Colunas principais |
| :--- | :--- |
| `etapas` | id, nome, ordem (Corte→Costura→Montagem→Acabamento→Embalagem) |
| `maquinas` | id, nome, etapa_id, capacidade_hora |
| `modelos` | id, codigo, nome, linha, colecao |
| `ordens_producao` | id, numero, modelo_id, quantidade_planejada, data_abertura, prazo, prioridade, status |
| `ordens_etapas` | id, ordem_id, etapa_id, sequencia, quantidade_prevista, inicio, fim, maquina_id |
| `apontamentos` | id, ordem_etapa_id, data_hora, quantidade_boa, refugo, retrabalho, operador, motivo_refugo |
| `paradas` | id, maquina_id, inicio, fim, motivo |
| `materiais` | id, codigo, nome, unidade, estoque_atual, ponto_reposicao, lead_time_dias |
| `bom` | modelo_id, material_id, quantidade_por_par |

## 🔧 As 8 ferramentas (`tools.py`)

| Ferramenta | O que retorna |
| :--- | :--- |
| `descrever_tabelas()` | `CREATE TABLE` de todas as tabelas |
| `consultar_banco(sql)` | SELECT read-only → `{colunas, linhas}` |
| `resumo_ordens(status?, atrasadas?)` | OPs com progresso_pct, dias_para_prazo, status_calculado |
| `oee_etapa(etapa, dias=7)` | OEE simplificado (disponibilidade × performance × qualidade) |
| `gargalos(dias=7)` | WIP, throughput/dia e refugo% por etapa, ranqueado |
| `alertas_materiais()` | Materiais abaixo do ponto de reposição ou insuficientes para OPs abertas |
| `sugerir_sequenciamento(limite=5)` | **Proposta** (não altera o banco) com motivo e risco de material |
| `relatorio_producao(dias=7)` | Agregado: OPs atrasadas, OEE por etapa, gargalo, top refugos, alertas |

## ▶️ Como rodar

Pré-requisitos: Python 3.12 (3.14 tem incompatibilidade conhecida com o Chainlit 2.x) e um gateway OpenAI-compatible rodando (ex.: [OmniRoute](https://github.com/diegosouzapw/omniroute)) em `http://localhost:20128/v1`.

~~~bash
python -m venv .venv
source .venv/Scripts/activate        # Git Bash (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
cp .env.example .env                  # preencher LLM_API_KEY, LLM_MODEL

python scripts/gerar_dados.py         # gera data/producao.db
python agent.py "Quais OPs estão atrasadas?"   # CLI
~~~

### Chatbot visual (Chainlit)

~~~bash
./.venv/Scripts/chainlit.exe run app.py -w    # abre http://localhost:8000
~~~

Interface com **5 starters** (perguntas rápidas), histórico por sessão (multi-turno) e tool calls visíveis no fluxo. Sidebar tem botão "Nova conversa".

### CLI (opcional)

~~~bash
./.venv/Scripts/python agent.py "Qual etapa é o gargalo esta semana?"
./.venv/Scripts/python agent.py "Tem risco de falta de material?"
~~~

### Testes

~~~bash
./.venv/Scripts/python -m pytest tests/ -v
~~~

6 testes cobrindo: schema, SELECT, bloqueio de DROP, OEE 0..1, estrutura de alertas, e **não-alteração do banco** pelo sequenciamento.

## 💬 Exemplos de perguntas (5 starters)

1. "Quais OPs estão atrasadas e por quê?"
2. "Qual etapa é o gargalo esta semana? Mostre o OEE."
3. "Tem risco de falta de material para as OPs abertas?"
4. "Sugira a sequência de produção para os próximos 5 dias."
5. "Gere o relatório de produção dos últimos 7 dias."

## 🛠️ Decisões de projeto

- **Read-only em duas camadas:** URI `mode=ro` no SQLite + bloqueio de query não-SELECT em `consultar_banco`.
- **Human-in-the-loop:** `sugerir_sequenciamento` retorna `aviso: "Proposta para aprovação humana; o agente não altera o banco."`. O agente repete esse aviso no texto final.
- **OEE simplificado documentado:** `disponibilidade × performance × qualidade`; a `observacao` na resposta deixa claro que não considera ociosidade planejada.
- **Erros como JSON** (`{"erro": "..."}`) — o agente lê e se recupera; nunca quebra o servidor.
- **Dados sintéticos determinísticos** (`random.seed(42)`): o banco é reproduzível e o próprio agente pode detectar inconsistências (ex.: prazo < data_abertura em OPs antigas).
- **LangChain 1.x (`create_agent`)** com `@tool` para cada função — o modelo decide quando e qual chamar via function calling.
- **Chainlit** em vez de Streamlit para UI de chat: streaming de steps, histórico por sessão, aparência de chatbot.
- **Python 3.12** no `.venv` (não 3.14) — Chainlit 2.x tem `NoEventLoopError` conhecido em 3.14.

## ⚠️ Limitações conhecidas e próximos passos

- **Dados sintéticos:** não há integração com ERP/MES real; o schema imita o núcleo de um PCP calçadista.
- **Sem autenticação:** Chainlit roda local sem login; em produção exigiria auth.
- **Sem retry/backoff** nas chamadas ao LLM — um 429/5xx transitório encerra a execução.
- **OEE simplificado:** `performance = boa / (capacidade_hora × 8 × dias)`; em períodos curtos com poucos apontamentos o valor fica artificialmente baixo (o agente interpreta como "desempenho crítico", que é o que o dado mostra).
- **Sem streaming token-a-token** na UI (Chainlit mostra steps, mas o texto final aparece de uma vez).
- **Sem validação da saída do LLM** contra os dados (números citados não são reconferidos).
- **Sem testes de UI** (só `tools.py` tem cobertura).
- **Deploy:** Chainlit roda local (`localhost:8000`); para deploy público exigiria endpoint OpenAI-compatible acessível e auth.

## 👤 Autor

Desenvolvido por Fernando K.