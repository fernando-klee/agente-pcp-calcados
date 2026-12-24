---
name: python-quality
description: Orienta o Claude Code a manter qualidade, organizacao, legibilidade e confiabilidade do codigo Python neste projeto PCP.
---

# Skill: python-quality

## 1. Versoes e tecnologias

- **Python 3.12**: Versao oficial do projeto. Chainlit 2.x tem incompatibilidade conhecida com Python 3.14 (`NoEventLoopError`). Todas as orientacoes de configuracao e execucao devem considerar o Python 3.12 como alvo padrao.
- **LangChain 1.x**: Versao utilizada para o agente (`create_agent`, `@tool`, function calling). Nao introduzir APIs de versoes anteriores ou posteriores sem justificativa tecnica.
- **Chainlit**: Framework de interface de chat (`app.py`, `public/custom.css`, `.chainlit/config.toml`). Versao 2.x compativel com Python 3.12.
- **SQLite**: Banco de dados relacional embutido (`data/producao.db`). Acesso read-only via URI `mode=ro` + validao `startswith("select")` em `consultar_banco()`.
- **Pytest**: Framework de testes (`tests/test_tools.py` com 6 testes). Utilizado para validacao das ferramentas `tools.py`.
- **Outras dependencias**: Confirmar em `requirements.txt` e arquivos de configuracao do projeto.

Nao inventar versoes. Confirmar nos arquivos de configuracao e dependencias oficiais.

## 2. Organizacao e arquitetura

Preservar a arquitetura existente do projeto:

- `tools.py`: Implementa as 8 funcoes de consulta ao banco de dados. Contem toda a l legica de acesso a dados, funcoes auxiliares privadas (com prefixo `_`) e operacoes sobre o SQLite. Nao dividir esta logica de forma inadequada.
- `agent.py`: Configura o agente LangChain. Importa todas as ferramentas de `tools.py`, envolve cada uma em um `@tool` e as disponibiliza via lista `TOOLS`. Define o `model` e o `SYSTEM_PROMPT`. Nao duplicar a logica das ferramentas aqui -- `agent.py` so envolve as funcoes em `@tool`.
- `app.py`: Interface Chainlit. Define os 5 starters, o historico por sessao e o fluxo de mensagens. Nao contem logica de processamento de dados -- apenas a UI.
- `scripts/gerar_dados.py`: Gera o banco de dados `data/producao.db` de forma deterministica (`random.seed(42)`). Nao alterar o seed ou a logica de geracao sem necessidade.
- `tests/`: Contem 6 testes pytest que cobrem as ferramentas `tools.py`. Nao modificar testes para fazer implementacoes incorretas passarem.
- `README.md`: Documentacao do projeto. Qualquer mudanca em instalacao, configuracao ou execucao deve refletir o comportamento real do codigo.
- `AGENTS.md`: Regras para agentes de codigo. Qualquer mudanca que afete as regras de seguranca ou uso do agente deve ser comunicada.

Nao transferir responsabilidades entre arquivos sem justificativa tecnica.

Evitar duplicacao de codigo e manter responsabilidades bem definidas.

## 3. Boas práticas Python

Seguir boas prativas de desenvolvimento Python:

- **Codigo simples, legivel e organizado**: As funcoes devem ter uma unica responsabildade clara. Funcoes com muitas linhas ou que fazem varias coisas devem ser refatoradas com parcimonia, apenas quando houver justificativa concreta.
- **Nomes de variaveis e funcoes descritivos**: As funcoes ja possuem nomes como `descrever_tabelas`, `consultar_banco`, `resumo_ordens`, `oee_etapa`, `gargalos`, `alertas_materiais`, `sugerir_sequenciamento`, `relatorio_producao`. Manter esta convencao.
- **Funcoes com responsabilidades bem definidas**: Cada funcao em `tools.py` tem um proposito especifico (ex: `oee_etapa` calcula OEE, `alertas_materiais` verifica estoque). Nao mesclar responsabilidades diferentes em uma mesma funcao sem necessidade.
- **Evitar funcoes excessivamente grandes**: As funcoes atuais ja sao modulares o suficiente. Nao alongar funcoes existentes sem necessidade.
- **Evitar duplicacao de logica**: Esta e uma regra chave do AGENTS.md: "Nao duplicar logica entre `tools.py` e `agent.py`. `agent.py` so envolve as funcoes em `@tool`." Qualquer tentativa de duplicar ou mover logica deve ser analisada criteriosamente.
- **Utilizar type hints quando apropriado**: As assinaturas ja utilizam type hints como `str | None = None`, `bool = False`, `int`. Manter este padrao em futuras adicoes.
- **Utilizar docstrings para funcoes e ferramentas publicas**: Cada funcao em `tools.py` e `agent.py` possui docstring com descricao e exemplos de uso (`>>>`). Manter este padrao.
- **Evitar dependencias desnecessarias**: O projeto ja possui um `requirements.txt` definido. Nao adicionar novas dependencias sem justificativa concreta e comprovada.
- **Evitar abstracoes excessivas**: O projeto e direto -- ferramentas SQL diretas, funcoes de negocio claras. Nao introduzir camadas de abstracao que nao agreguem valor.
- **Manter compatibilidade com Python 3.12**: Todas as orientacoes, codigos e sugestoes devem ser compativeis com Python 3.12. Evitar sintaxe ou bibliotecas so compativeis com versoes superiores sem necessidade.

Nao refatorar codigo que ja funciona sem uma justificativa concreta.

## 4. LangChain e agente

Respeitar a implementacao atual baseada em LangChain 1.x:

- **Preservar o uso de `create_agent` e `@tool`**: O agente e criado via `create_agent(model, tools=TOOLS, system_prompt=SYSTEM_PROMPT)`. Cada tool e definida como funcao em `tools.py` e envolvida por um wrapper `@tool` em `agent.py`. Nao introduzir estruturas diferentes sem justificativa.
- **Nao introduzir APIs antigas ou obsoletas**: O projeto usa recursos atuais da versao 1.x do LangChain. Nao retornar a APIs de versoes anteriores (tipo `Agent` antigo, `execute` antigo, etc.) sem necessidade.
- **Nao duplicar logica das ferramentas**: Esta e uma regra critica. `agent.py` apenas envolve as funcoes em `@tool`. As implementacoes reais estao em `tools.py`. Qualquer tentativa de mover a implementacao para `agent.py` ou duplicar o codigo deve ser rejeitada.
- **Preservar a separacao entre ferramentas, agente e interface**: `tools.py` (lógica), `agent.py` (agente LangChain), `app.py` (Chainlit). Manter esta separacao clara.
- **Manter as ferramentas coerentes com os dados disponiveis no banco**: As funcoes devem operar sobre o schema do banco `data/producao.db`. Nao inventar resultados ou informacoes que nao correspondam aos dados reais.
- **Nao inventar resultados ou informacoes de producao**: Todas as respostas devem se basear nos dados retornados pelas ferramentas. O agente nao deve alucinar numeros ou criar dados inexistentes.
- **Preservar o comportamento de retorno de erros no formato JSON `{"erro": "..."}`**: Todas as ferramentas retornam erros assim. Nao mudar esse padrao. O agente Chainlit lida com esses JSONS e exibe ao usuario sem quebrar.

## 5. Testes automatizados

Orientar a utilizacao do Pytest:

- **Executar os testes existentes após modificacoes relevantes**: Sempre que houver mudanca em `tools.py`, `agent.py` ou qualquer ferramenta, executar `./.venv/Scripts/python -m pytest tests/ -v` para verificar que os 6 testes ainda passam.
- **Criar testes para novas funcionalidades**: Se uma nova tool for adicionada (seguindo o protocolo: `tools.py` -> `@tool` em `agent.py` -> documentar no `README` -> teste em `tests/test_tools.py`), garantir que ela tenha testes correspondentes.
- **Testar casos normais, limites e erros**: Os testes atuais cobrem schema, SELECT, bloqueio de DROP, OEE entre 0 e 1, estrutura de alertas e nao-alteracao do banco. Novos testes devem seguir este patro.
- **Evitar testes dependentes de servicos externos**: Os testes utilizam o banco deterministico `data/producao.db`. Nao introduzir testes que dependam de servidores externos, APIs ou rede.
- **Nao utilizar dados reais de producao**: Os dados sao sinteticos e deterministicos (`random.seed(42)`). Nao referenciar ou utilizar dados de ambiente de producao real nos testes.
- **Preservar os testes de seguranca do SQLite**: `test_consultar_banco_drop_bloqueado` e `test_sequenciamento_nao_altera_banco` sao cruciais. Nao modificar estes testes para remover ou enfraquecer as verificacoes de seguranca.
- **Nao modificar testes apenas para fazer uma implementacao incorreta passar**: Se um teste falhar, corrigir a implementacao, nao o teste.
- **Garantir que novas ferramentas tenham testes correspondentes**: O protocolo de adicao de nova ferramenta inclui adicionar teste em `tests/test_tools.py`.

Sempre que uma ferramenta for adicionada, verificar se ela possui testes adequados.

## 6. Tratamento de erros e confiabilidade

- **Evitar capturar excecoes sem necessidade**: As funcoes ja utilizam `try/except` para retornar JSON `{"erro": "..."}`. Nao adicionar `try/except` desnecessario que mascare erros.
- **Nao ocultar erros importantes**: As mensagens de erro devem ser claras e ajudar a identificar o problema (ex: "Somente consultas SELECT sao permitidas", "Erro SQL: ...").
- **Retornar mensagens de erro claras e consistentes**: O padrao e `json.dumps({"erro": str(e)}, ensure_ascii=False)` ou mensagens especificas. Manter esta consistencia.
- **Nao expor chaves de API, tokens ou informacoes sensiveis**: As mensagens de erro nao devem conter detalhes internos do sistema, caminhos de arquivos desnecessarios ou credenciais.
- **Preservar o uso de variaveis de ambiente para configuracoes sensiveis**: As chaves e configuracoes vao em `.env` (nao versionado) e sao lidas via `load_dotenv()` em `agent.py`. Nao endurecer credenciais no codigo.
- **Nunca adicionar `.env` ao Git**: O `.env` ja esta no `.gitignore`. Mantendo esta seguranca.
- **Não comprometer o funcionamento das ferramentas quando ocorrer uma falha na LLM**: Se a chamada ao LLM falhar (429, 5xx, timeout), as ferramentas devem retornar erro apropriado, nao quebrar o Chainlit ou retornar dados incompletos.

## 7. Qualidade e manutencao

Antes de concluir uma alteracao:

1. **Revisar o codigo modificado**: Verificar se as mudancas atendem ao proposto sem introduzir regressoes.
2. **Verificar imports e dependencias**: Assegurar que todos os imports estao corretos e necessarios.
3. **Executar os testes pertinentes**: Rodar `pytest tests/ -v` e confirmar que os testes passam.
4. **Corrigir problemas identificados**: Se os testes falharem, corrigir a causa raiz.
5. **Verificar se a documentacao precisa ser atualizada**: Se arquitetura ou comportamento mudar, atualizar `README.md` e as Skills relevantes.
6. **Informar claramente quais arquivos foram modificados**: Registrar mudanças para futura referencia.
7. **Apresentar os resultados dos testes executados**: Comunicar o status (passando/falhando) dos testes.

Nao afirmar que os testes passaram sem realmente executá-los.

Nao fazer alteracoes fora do escopo solicitado.

## 8. Documentacao

Manter o README atualizado quando houver mudancas em:

- Instalacao.
- Configuracao.
- Variaveis de ambiente.
- Execucao da aplicacao.
- Ferramentas disponiveis.
- Arquitetura.
- Testes.
- Limites conhecidas.

A documentacao deve refletir o comportamento real do codigo.

Quando houver mudancas nas Skills `pcp-domain` ou `safe-sqlite`, tambem atualizar as orientacoes nelas contidas.

## 9. Convencoes Git

Respeitar as convencoes existentes no projeto.

Quando forem solicitadas mensagens de commit, utilizar Commits Convenccionais, com tipos apropriados:

- `feat`: nova funcionalidade.
- `fix`: correcao de bug.
- `docs`: mudancas na documentacao.
- `test`: adicao ou correcao de testes.
- `refactor`: refatoracao que nao corrige bug nem adiciona feature.
- `chore`: tarefas de manutencao (ex: atualizacao de configuracao).

Não realizar commits ou pushes sem solicitacao explicit do usuario.

## 10. Restricoes importantes

- Nao alterar a arquitetura sem necessidade.
- Nao adicionar dependencias sem justificativa.
- Nao remover funcionalidades existentes sem autorizacao.
- Nao modificar o banco de dados de producao.
- Nao remover protecoes de seguranca existentes.
- Nao alterar `.env`.
- Nao criar funcionalidades ficticias.
- Nao afirmar que algo foi implementado quando apenas foi recomendado.
- Nao realizar refatoracoes amplas quando uma alteracao pequena resolver o problema.

# Instrucoes de utilizacao

Esta Skill deve ser consultada sempre que o Claude Code trabalhar com desenvolvimento, manutencao, refatoracao, testes, documentacao ou correcao de codigo Python neste projeto.

Quando houver conflito entre uma melhoria genérica e as regras de seguranca ou arquitetura especificas do projeto, preservar as regras documentadas nas Skills `pcp-domain` e `safe-sqlite`.

## Restricoes de execucao desta tarefa

- Criar somente `.claude/skills/python-quality/SKILL.md`.
- Nao executar agentes auxiliares.
- Nao alterar permissoes.
- Nao modificar arquivos existentes do projeto.
- Nao alterar banco de dados ou dados sinteticos.
- Nao executar comandos alternativos para contornar bloqueios de seguranca.
- Depois de criar, ler o arquivo e verificar seu conteudo.
- Confirmar o caminho completo e a quantidade de linhas.
- Verificar se as tres Skills estao presentes na pasta `.claude/skills/`.

Nao faca nenhuma outra alteracao no projeto.