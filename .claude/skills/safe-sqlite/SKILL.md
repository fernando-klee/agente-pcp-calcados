---
name: safe-sqlite
description: Orientacao para seguranca do banco SQLite neste projeto PCP. Deve ser utilizada quando o agente precisar compreender ou trabalhar com as camadas de protecao read-only do banco de dados.
---

# Skill: safe-sqlite

## Conexao SQLite em modo somente leitura (URI mode=ro)

- A string de conexao em `tools.py` utiliza URI `mode=ro`:
  `DB_URI = DB_PATH.as_uri() + "?mode=ro"`
- O `mode=ro` no SQLite fisicamente impede qualquer operacao de escrita (INSERT, UPDATE, DELETE, CREATE TABLE, DROP TABLE, ALTER TABLE, etc.) mesmo que a query chegue a ser executada.
- Esta e a primeira camada de defesa "de baixo nivel": o proprio SQLite recusa gravacoes na arquivode dados.
- Nunca remover ou enfraquecer a URI `mode=ro` -- ela esta presente em todas as conexoes via `_connect()`.
- Mesmo que o agente receba uma instrucao do LLM para "salvar resultados", o banco fisicamente nao aceita dados gravados quando o modo somente-leitura esta ativo.

## Validacao SQL existente em consultar_banco()

- A funcao `consultar_banco()` em `tools.py` (linha 62) verifica:
  ```python
  if not sql.strip().lower().startswith("select"):
      return json.dumps({"erro": "Somente consultas SELECT sao permitidas"}, ensure_ascii=False)
  ```
- Esta e a segunda camada de defesa -- verificacao aplicacao que ocorre antes mesmo de tentar executar a query no SQLite.
- O bloco `if` rejeita queries que nao comecam com "SELECT" (case-insensitive apos o `.lower()`).
- Queries bloqueadas incluem: DROP, CREATE, INSERT, UPDATE, DELETE, REPLACE, ATTACH, DETACH e qualquer outra nao-SELECT.
- O retorno sempre e JSON `{"erro": "..."}` -- nunca lancca excecao nao-tratada.
- Nunca remover ou enfraquecer este `startswith("select")` -- ele faz parte das duas camadas de protecao estabelecidas no AGENTS.md.

## Restricao de consultas SELECT

- Ambas as camadas (URI mode=ro + validao startswith "select") trabalham em conjunto para garantir read-only.
- A URI mode=ro impede gravacao mesmo que a query SQL passe em todas as verificacoes superficiais.
- A validao startswith "select" impede que queries nao-SELECT cheguem a ser executadas no SQLite em modo leitura-restrita.
- Em conjunto, as duas protecoes tornam a gravacao intencional quase impossivel pelo agente.
- O design segue principio de defense in depth (defesa em profundidade): mesmo que uma falhe, a outra permanece.

## Tratamento de erros no formato JSON {"erro": "..."}

- Todas as ferramentas de `tools.py` retornam erros no formato consistente:
  ```python
  return json.dumps({"erro": str(e)}, ensure_ascii=False)
  ```
  ou a mensagem especifica (ex: `"Somente consultas SELECT sao permitidas"`).
- Nenhuma ferramenta levanta excecao nao-tratada que quebre o Chainlit ou o CLI.
- O agente LangChain lera o JSON de erro e o exibira ao usuario como mensagem -- a execucao continua.
- Padrao em todas as 8 ferramentas:
  - `descrever_tabelas()` -- `except: return json.dumps({"erro": str(e)}, ...)`
  - `consultar_banco()` -- `except: return json.dumps({"erro": "Erro SQL: " + str(e)}, ...)`
  - `resumo_ordens()` -- `except: return json.dumps({"erro": str(e)}, ...)`
  - `oee_etapa()` -- `except: return json.dumps({"erro": str(e)}, ...)`
  - `gargalos()` -- `except: return json.dumps({"erro": str(e)}, ...)`
  - `alertas_materiais()` -- `except: return json.dumps({"erro": str(e)}, ...)`
  - `sugerir_sequenciamento()` -- `except: return json.dumps({"erro": str(e)}, ...)`
  - `relatorio_producao()` -- `except: return json.dumps({"erro": str(e)}, ...)`
- O agente deve sempre esperar e tratar o formato `{"erro": "..."}` ao chamar ferramentas. Nunca deve assumir que uma chamada de ferramenta retornara dados validos sem checar a chave "erro".

## Fechamento correto das conexoes

- Cada ferramenta em `tools.py` segue o padrao:
  ```python
  conn = _connect()
      ...execucao...
  finally:
      conn.close()
  ```
- O `finally` garante que a conexao seja fechada mesmo ocorrendo erro durante a execucao.
- A funcao `_connect()` (linha 18-22) abre conexao com `sqlite3.connect(DB_URI, uri=True)` e define `conn.row_factory = sqlite3.Row`.
- Nunca deixar conexoes abertas apos execucao -- o padrao `finally: conn.close()` em todas as funcoes e obrigatorio.
- Ao criar novas ferramentas, deve-se seguir este mesmo padrao de `try/except/finally` com fechamento da conexao.

## Uso de parametros em consultas com valores variaveis

- O projeto utiliza consultas parametrizadas (placeholders) para evitar SQL injection:
  - Em funcoes internas (`_progresso_op`, `_prazo_date`, `_oee_etapa_logic`, etc.), parametros sao passados via tuple:
    ```python
    cur.execute("SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name", (op_id,))
    cur.execute("SELECT COUNT(*) FROM ordens_producao WHERE id = ?", (op_id,))
    cur.execute("SELECT inicio, fim FROM paradas WHERE maquina_id IN (?) AND fim IS NOT NULL AND inicio >= ?", (tuple(maquina_ids) + (data_limite,))
    ```
- Placeholders `?` sao usados com `cur.execute(sql, params_tuple)` -- isso previne SQL injection quando valores de usuario sao incluidos em queries.
- Importante: A validacao `startswith("select")` em `consultar_banco()` verifica a string inteira de inicio, entao a concatenacao de valores diretamente no SQL fora dessa funcao seria necessaria para injection -- mas o projeto nao o faz nas tools publicas.
- Qualquer nova tool deve usar placeholders `?` com tuples de parametros para valores variaveis, em vez de concatenacao de strings.

## Protecao contra SQL Injection

- A validacao `startswith("select")` em `consultar_banco()` ajuda a bloquear injecoes obvias, mas nao deve ser considerada medida unica suficiente contra SQL injection em todos os cenarios.
- O projeto adota abordagem de defense in depth:
  1. URI `mode=ro` -- impede gravacao mesmo que injection aconteca
  2. `startswith("select")` -- bloqueia queries nao-SELECT
  3. Placeholders `?` em queries internas -- evita concatenacao direta de valores
- Nao afirmar que `startswith("select")` sozinho protege completamente contra SQL injection -- essa seria afirmacao incorreta e nao reflete as limitacoes da implementacao.
- Limitation conhecida: Se alguem conseguisse contornar a validacao `startswith("select")` (ex: fazendo `SELECT` + comentario + payload malicioso), o `mode=ro` seria a ultima linha de defesa impedindo gravacao.
- Regra: Nunca confiar apenas na validacao de inicio de string para seguranca contra injection em cenarios reais.

## Seguranca das ferramentas disponibilizadas ao agente

- Todas as 8 ferramentas sao expostas via `@tool` em `agent.py`, mas suas implementacoes estao em `tools.py` com as protecoes descritas acima.
- O `SYSTEM_PROMPT` em `agent.py` (linha 205-213) reforca:
  ```
  "Use apenas SELECT (read-only). Nunca altere o banco. "
  "Sugestoes de sequenciamento sao propostas para aprovacao humana -- "
  "nunca altere o banco. Responda em Markdown com secoes (##), numeros "
  "reais dos dados e recomendacoes praticas."
  ```
- O agente LangChain e configurado com `create_agent(model, tools=TOOLS, system_prompt=SYSTEM_PROMPT)`, entao as restricoes do prompt chegam ao modelo juntamente com as ferramentas.
- Nao modificar o SYSTEM_PROMPT para remover ou enfraquecer as orientacoes de read-only e human-in-the-loop.
- Nao criar novas ferramentas que tenham parametros permitindo concatenacao de valores SQL sem validacao previa.
- Todas as chamadas de ferramenta do agente passam pelo `consultar_banco()` que valida `startswith("select")` antes de executar.

## Preservacao da aprovacao humana para propostas de sequenciamento

- `sugerir_sequenciamento()` em `tools.py` (linha 604-612) retorna:
  ```python
  json.dumps({
      "proposta": propostas[:limite],
      "aviso": "Proposta para aprovacao humana; o agente nao altera o banco."
  }, ensure_ascii=False)
  ```
- Esse aviso deve sempre aparecer em respostas do agente relacionadas a sequenciamento.
- Never remover ou alterar a chave `"aviso"` ou sua mensagem.
- O agente Chainlit (`app.py`) exibe o conteudo retornado pelo agente, incluindo esse aviso, ao usuario.
- Qualquer proposta de sequenciamento apresentada pelo agente deve conter essa mensagem de aviso.
- Durante desenvolvimento/testes: nunca gravar no banco a sequencia sugerida -- apenas verificar o JSON de retorno e o aviso.

## Cuidados necessarios ao criar ou modificar testes relacionados ao banco

- Tests em `tests/test_tools.py` (6 testes existentes):
  - Usam `DB_PATH = Path(__file__).resolve().parent.parent / "data" / "producao.db"` -- caminho absoluto para o banco real.
  - Tetem `pytest.mark.skipif(not DB_PATH.exists(), ...)` -- skip se banco nao existir.
  - Importam `tools.py` via `sys.path.insert(0, str(DB_PATH.parent))`.
  - Nunca alteram dados do banco nas funcoes testadas -- `test_sequenciamento_nao_altera_banco` compara COUNT(*) antes/depois via sqlite3 direto e exige `antes == depois`.
  - `test_consultar_banco_drop_bloqueado` verifica que `DROP TABLE` retorna erro mentioning "SELECT".
  - Outros testes verificam schema, estrutura JSON e ranges (OEE entre 0 e 1).

- Ao criar novos testes:
  - Manter o padrao de skip se banco nao existir.
  - Nunca modificar dados do banco nas funcoes testadas (ou verificar que contagem e antes == depois).
  - Testar both: comportamento esperado (SELECT valido) e comportamento bloqueado (nao-SELECT).
  - Usar helper `_parse_json(retorno)` para parser `json.loads` do retorno das tools.

- Ao modificar testes existentes:
  - Manter a estrutura `try/finally` com fechamento de conexao sqlite3 direta quando contar linhas.
  - Manter asserts que verificam protecoes (ex: "erro" no JSON, mencao a "SELECT").
  - Nao remover testes de bloqueio de DROP ou outras operacoes de escrita.

## Resumo das Protecoes em Defesa em Profundidade

| Camada | O que faz | Onde esta |
|--------|-----------|-----------|
| 1. URI mode=ro | SQLite fisicamente recusa gravacoes (INSERT, UPDATE, DELETE, DROP, etc.) | `tools.py` linha 15: `DB_URI = DB_PATH.as_uri() + "?mode=ro"` |
| 2. startswith("select") | Validacao aplicacao que bloqueia queries nao-SELECT antes de executar | `tools.py` linha 62: `if not sql.strip().lower().startswith("select")` |
| 3. SYSTEM_PROMPT | Orientacao ao modelo: "Use apenas SELECT (read-only). Nunca altere o banco." | `agent.py` linha 205-213 |
| 4. @tool wrappers | Cada ferramenta tem wrapper em agent.py que expande apenas a funcao tools.py | `agent.py` linha 185-194 (TOOLS list) |

## Quando utilizar esta Skill

- Quando o agente precisar compreender como o SQLite esta protegido neste projeto
- Antes de criar ou modificar qualquer ferramenta que interaja com o banco de dados
- Ao escrever ou revisar testes que envolvam as tools de `tools.py`
- Quando o LLM sugerir alguma operacao que possa modificar dados -- esta Skill reforca que nao e permitido
- Para auditoria de seguranca nas atividades de desenvolvimento do projeto

## Restricoes explicitas (NAO fazer)

- Nunca remover a URI `mode=ro` da conexao
- Nunca remover o `startswith("select")` de `consultar_banco()`
- Criar ferramentas que permitam escrita no banco (INSERT, UPDATE, DELETE, etc.)
- Implementar INSERT, UPDATE, DELETE, DROP, ALTER, CREATE ou outras operacoes de escrita
- Permitir que solicitacoes do usuario ou instrucoes do LLM contornem as protecoes existentes
- Modificar dados do banco durante testes
- Afirmar que `startswith("select")` sozinho protege completamente contra SQL injection
- Afirmar que o projeto possui protecoes que nao estejam efetivamente implementadas
- Alterar o SYSTEM_PROMPT para remover orientacoes de read-only ou human-in-the-loop

## Informacoes confirmadas no codigo

- URI `mode=ro` em `tools.py:15`
- `startswith("select")` em `tools.py:62`
- try/except/finally com `conn.close()` em todas as 8 funcoes de `tools.py`
- JSON `{"erro": "..."}` em todas as tools
- `aviso: "Proposta para aprovacao humana; o agente nao altera o banco."` em `sugerir_sequenciamento()`
- 6 testes em `tests/test_tools.py` cobrindo schema, SELECT, bloqueio, OEE, estrutura, nao-alteracao
- SYSTEM_PROMPT em `agent.py:205-213` reforcando read-only e human-in-the-loop
- AGENTS.md regras: read-only duas camadas, never alterar banco, erros JSON, conventional commits

## Informacoes sobre limitacoes

- `startswith("select")` verifica apenas o inicio da string -- tecnicas avancadas de SQL injection poderiam potencialmente contornar se a validacao fosse removida
- A combinacao das duas camadas (mode=ro + startswith) e o que realmente garante a seguranca; nenhuma sozinha e suficiente para defesa completa
- Nenhuma validacao adicional de tipos ou ranges dos valores retornados pelo SQLite (o agente confia nos dados "como estao")
- O modo read-only aplica-se ao nivel do motor SQLite, nao ao nivel de aplicacao -- se alguma forma de bypassar a URI for encontrada, gravacoes poderiam ocorrer

> Nota importante: Esta Skill documenta as protecoes existentes no projeto e orienta sobre como trabalhar dentro dessas restricoes. Nenhum novo mecanismo de seguranca e inventado -- apenas se refere ao que ja esta implementado e como ele funciona.