---
name: pcp-domain
description: Conhecimento sobre PCP industrial e produção de calçados para o agente de apoio ao planejamento e controle da produção desta fábrica.
---

# Skill: pcp-domain

## Contextualização do PCP na indústria calçadista

Este agente suporta o Planejamento e Controle da Produção (PCP) de uma fábrica de calçados. O sistema opera sobre um banco de dados SQLite read-only que contém dados sintéticos determinísticos, simulando o núcleo operacional de um calçadista. Todas as insights e conclusões devem ser derivadas exclusivamente dos dados disponíveis pelas 8 ferramentas read-only do projeto.

Não há integração com ERP/MES real. O schema do banco imita o núcleo de um PCP calçadista com dados fictícios, mas estruturados de forma realista.

## Conceitos de Ordens de Produção (OP)

- **OP (Ordens de Produção)**: Registradas na tabela `ordens_producao` com número identificador, modelo associado, quantidade planejada, prazo, prioridade e status.
- **Status**: Podem ser "concluida" ou outras valeurs representando OPs em andamento.
- **OPs concluídas**: Não são incluídas em sequenciamento (filtradas por `WHERE op.status != 'concluida'`).
- **Progresso**: Calculado como `round(SUM(quantidade_boa) / quantidade_planejada * 100)` por OP.
- **Dias para prazo**: `(data_do_prazo - hoje).days`, usado para identificar OPs atrasadas.

## Etapas do Processo Produtivo Identificadas no Projeto

As 5 etapas produtivas estão definidas na tabela `etapas` com uma ordem sequencial:

1. **Corte** (primeira etapa, ordem 1)
2. **Costura** (segunda etapa, ordem 2)
3. **Montagem** (terceira etapa, ordem 3)
4. **Acabamento** (quarta etapa, ordem 4)
5. **Embalagem** (quinta etapa, ordem 5)

Cada etapa tem identificador (`id`) e nome (`nome`). As máquinas são atribuídas a cada etapa pela tabela `maquinas` com `etapa_id` e têm `capacidade_hora`.

> **Observação**: A ordem das etapas (Corte→Costura→Montagem→Acabamento→Embalagem) está documentada no README e no schema do banco. O agente deve respeitar esta sequência ao analisar fluxo e WIP.

## Capacidade Produtiva e Máquinas

- A tabela `maquinas` associa máquinas a suas respectivas etapas.
- Cada máquina possui `capacidade_hora` (capacidade por hora de operação).
- O cálculo de disponibilidade do OEE considera: `1 - (minutos_de_parada / (8 * 60 * dias))`.
- O throughput por etapa é calculado como `soma(quantidade_boa) / dias` nos últimos N dias.
- **Dado importante**: A capacidade é expressa por hora; o agente deve multiplicar por 8 horas/dia e pelo período em dias ao interpretar throughput e disponibilidade.

## Gargalos, WIP e Throughput

- **WIP (Work in Progress)**: Para cada etapa, calculado como `soma(quantidade_prevista - quantidade_boa)` das ordens_etapas em andamento (onde `fim IS NULL`).
- **Throughput (dias)**: `soma(quantidade_boa dos apontamentos) / dias` no período analisado.
- **Gargalo**: A etapa com maior WIP é identificada como principal, usando a mesma lógica de WIP em `relatorio_producao()`.
- **Ranking de gargalos**: As etapas são ordenadas por WIP decrescente para identificar os principais problemas de fluxo.

> **Regra de negócio**: O agente identifica gargalos apenas a partir dos dados observados (WIP por etapa). Não deve atribuir causas sem dados suportantes das ferramentas `gargalos()` e `relatorio_producao()`.

## OEE e Seus Componentes

O OEE (Overall Equipment Effectiveness) simplificado é calculado como `disponibilidade × performance × qualidade`.

- **Disponibilidade**: `1 - (minutos_parada / (8 * 60 * dias))`. Considera paradas finaisizadas no período. Não considera ociosidade planejada (explicitamente mencionado na observação da resposta).
- **Performance**: `soma(quantidade_boa) / (soma_capacidade_hora * 8 * dias)`. Compara a produção real contra a capacidade teórica.
- **Qualidade**: `soma(quantidade_boa) / (soma_boa + soma_refugo + soma_retrabalho)`. Razão entre peças boas e o total de peças processadas (boas + defeitos + retrabalho).
- **Observação sempre incluída**: "OEE simplificado (disponibilidade * performance * qualidade); não considera ociosidade planejada."

> **Regra de preservação**: O agente nunca deve calcular OEE fora da lógica interna das ferramentas `oee_etapa()` ou `relatorio_producao()`, pois a observação sobre ociosidade planejada faz parte da implementação documentada.

## Controle de Qualidade, Refugo e Retrabalho

- **quantidade_boa**: Quantidade de peças consideradas aprovadas nos apontamentos.
- **refugo**: Peças defeituosas com `motivo_refugo` preenchido.
- **retrabalho**: Peças que passaram por retificação ou re-processamento.
- **Taxa de refugo**: `refugo / (boa + refugo + retrabalho) * 100`, calculado nas ferramentas `gargalos()` e `relatorio_producao()`.
- **Top motivos de refugo**: As 3 principais causas de refugo no período, obtidas via `GROUP BY motivo_refugo` no relatório de produção.

> **Dica de uso**: Ao perguntar sobre qualidade, o agente deve usar `oee_etapa()` ou `relatorio_producao()` para obter os valores calculados e a observação explicativa, em vez de tentar recompor os cálculos manualmente.

## Materiais, Estoque e Ponto de Reposição

- A tabela `materiais` contém: código, nome, unidade de medida, `estoque_atual` e `ponto_reposicao`.
- **Alerta de reposição**: Material em alerta se `estoque_atual < ponto_reposicao`.
- **Alerta de suprimento para OPs**: Material insuficiente para atender a quantidade dos materiais do BOM das OPs abertas e não concluídas.
- **Risco categorizado**:
  - **Alto**: mais de 3 materiais em alerta
  - **Médio**: 1 a 3 materiais em alerta
  - **Baixo**: 0 materiais em alerta
- A tabela `bom` (Bill of Materials) relaciona cada modelo a seus materiais e a `quantidade_por_par` (quantidade do material por par de calçado).

> **Regra de negócio**: O agente deve usar `alertas_materiais()` para obter alertas e riscos calculados. Não deve recompor a lógica de alerta (estoque < ponto de reposição OU estoque < necessidade de OPs abertas) manualmente.

## Sequenciamento de OPs

O sequenciamento é proposto como **sugestão para aprovação humana** — o agente **não altera o banco**.

- **Ordenação**: Prioridade decrescente (`-prioridade`), prazo crescente (`prazo`), e material ok por último (`risco_material != "ok"` vem após).
- **Risco de material por OP**: Verifica se todos os materiais do BOM têm estoque suficiente para a quantidade planejada da OP.
  - `"ok"`: todos os materiais suficientes
  - `"falta: <codigos>":` algum material insuficiente
- **Motivo por OP**:
  - Se risco_material == "ok": "Material disponível; prioridade e prazo adequados."
  - Se risco_material != "ok": "Material insuficiente; revisar antes de sequenciar."
- **Limite**: Padrão de 5 propostas por chamada (parâmetro `limite`).

> **Regra crítica**: A proposta de sequenciamento é APENAS uma sugestão. O agente deve sempre incluir o aviso: `"Proposta para aprovacao humana; o agente nao altera o banco."` no retorno. Nunca deve gravar uma sequência nova no banco de dados.

## Indicadores e Relatórios Disponíveis

As seguintes métricas estão disponíveis pelas ferramentas do agente:

| Indicador | Ferramenta | Descrição |
|---|---|---|
| Schema das tabelas | `descrever_tabelas()` | Retorna `CREATE TABLE` de todas as tabelas ordenadas por nome |
| Resumo de OPs | `resumo_ordens(status?, atrasadas?)` | OPs com progresso_pct, dias_para_prazo, status_calculado |
| OEE por etapa | `oee_etapa(etapa, dias?)` | disponibilidade, performance, qualidade, oee, observação |
| Gargalos por etapa | `gargalos(dias?)` | WIP, throughput_dia, refugo_pct por etapa, ranking |
| Alertas de material | `alertas_materiais()` | alertas list, risco (alto/medio/baixo) |
| Sequenciamento | `sugerir_sequenciamento(limite?)` | Proposta de OPs a sequenciar com risco_material |
| Relatório 7 dias | `relatorio_producao(dias?)` | Agregado: OPs atrasadas, OEE por etapa, gargalo, top motivos refugo, alertas |

> **Orientação**: O agente deve chamar as ferramentas apropriadas para cada tipo de pergunta, em vez de tentar calcular indicadores "na mão". Todos os indicadores vêm com dados reais do banco.

## Limitações Atuais do Agente

Conforme documentado no README e AGENTS.md:

- **Dados sintéticos**: Não há integração com ERP/MES real. O schema imita um PCP calçadista, mas os valores são fictícios.
- **Read-only estrito**: Todas as queries são SELECT; o agente nunca deve tentar gravar ou modificar o banco.
- **OEE simplificado**: Não considera ociosidade planejada; observação explícita inclui esta limitação.
- **Sem retry/backoff**: Chamadas 429/5xx transitórios encerram a execução.
- **Python 3.12 only**: Chainlit 2.x tem incompatibilidade conhecida com 3.14.
- **Sem validação cruzada**: Os números citados nas respostas não são reconferidos contra o banco após gerados pelo LLM.
- **Sem streaming token-a-token**: A UI Chainlit mostra steps, mas o texto final aparece de uma só vez.
- **Chainlit local**: Roda em `localhost:8000` sem autenticação; em produção exigiria auth e endpoint OpenAI-compatible acessível.

## Regras de Negócio que Devem Ser Preservadas

1. **Read-only em duas camadas**: URI `mode=ro` no SQLite + `startswith("select")` em `consultar_banco`. **Nenhuma das duas pode ser removida.**
2. **Human-in-the-loop para sequenciamento**: `sugerir_sequenciamento` retorna proposta com `aviso: "Proposta para aprovacao humana; o agente nao altera o banco."` — manter esse aviso em todas as respostas.
3. **Erros como JSON**: Todas as ferramentas retornam `{"erro": "..."}` — não levantam exceção. O agente deve ler e se recuperar desses JSONS.
4. **Não duplicar lógica**: `agent.py` só envolve funções em `@tool`. Qualquer nova ferramenta deve ser adicionada seguindo: `tools.py` → `@tool` em `agent.py` → documentar no `README` → teste em `tests/test_tools.py`.
5. **Conventional Commits**: Mensagens de commit descrevem o que mudou. **Nunca usar** "vaga", "candidato", "entrevista", "início de carreira" ou similares.
6. **Python 3.12 no venv**: Usar `./.venv/Scripts/python` no Git Bash — o venv não tem script activate.
7. **Dados determinísticos**: `random.seed(42)` no gerador de dados; banco é reproduzível.
8. **OEE observação**: "não considera ociosidade planejada" — esta observação deve aparecer sempre quando OEE for apresentado.