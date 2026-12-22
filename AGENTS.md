# AGENTS.md

Instruções para agentes de código que forem trabalhar neste repositório.

## Projeto

Agente de IA de PCP (Planejamento e Controle da Produção) para fábrica de calçados: LangChain 1.x (`create_agent` + tool calling) + Chainlit (chatbot) sobre um SQLite read-only. 8 ferramentas em `tools.py`.

## Como rodar

~~~bash
python -m venv .venv
source .venv/Scripts/activate        # Git Bash (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
cp .env.example .env
python scripts/gerar_dados.py         # gera data/producao.db

./.venv/Scripts/chainlit.exe run app.py -w   # chatbot em http://localhost:8000
./.venv/Scripts/python agent.py "pergunta"    # CLI
./.venv/Scripts/python -m pytest tests/ -v    # 6 testes
~~~

Pré-requisito: gateway OpenAI-compatible em `LLM_BASE_URL` (ex.: OmniRoute em `http://localhost:20128/v1`). Use **Python 3.12** no venv (Chainlit 2.x tem `NoEventLoopError` em 3.14).

## Estrutura

- `tools.py` — 8 ferramentas read-only (SQLite URI `mode=ro` + bloqueio de não-SELECT)
- `agent.py` — `create_agent(model, tools=TOOLS, system_prompt=SYSTEM_PROMPT)`; exporta `agent` e `SYSTEM_PROMPT`
- `app.py` — Chainlit: `@cl.set_starters`, `@cl.on_chat_start`, `@cl.on_message`
- `scripts/gerar_dados.py` — gera `data/producao.db` determinístico (`random.seed(42)`)
- `tests/test_tools.py` — 6 testes pytest
- `.chainlit/config.toml`, `public/custom.css` — config visual

## Regras

- **Nunca commitar `.env`.** `.env.example` é o template versionado.
- **Read-only em duas camadas:** URI `mode=ro` + `startswith("select")` em `consultar_banco`. Não remover nenhuma das duas.
- **Nunca alterar o banco** a partir do agente. `sugerir_sequenciamento` retorna proposta com `aviso` de aprovação humana — manter.
- **Erros de ferramenta retornam JSON** (`{"erro": "..."}`) — não exceção.
- **Não duplicar lógica entre `tools.py` e `agent.py`.** `agent.py` só envolve as funções em `@tool`.
- **Mensagens de commit** em Conventional Commits, descrevendo o que mudou. Nunca usar "vaga", "candidato", "entrevista", "início de carreira" ou similares.
- **Usar o Python do venv** (`./.venv/Scripts/python` no Git Bash) — o `.venv` não tem script `activate`.
- **Ao adicionar ferramenta nova:** incluir em `tools.py`, envolver em `@tool` em `agent.py`, documentar no README e adicionar teste em `tests/test_tools.py`.

## Limitações conhecidas

Ver seção "⚠️ Limitações conhecidas e próximos passos" no `README.md`.