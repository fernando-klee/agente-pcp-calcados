#!/usr/bin/env python3
"""Agente PCP (Planejamento e Controle da Producao) para fabrica de calcados.

Usa LangChain 1.x com tool calling sobre as 8 funcoes read-only de tools.py.
"""

import os
import sys

from dotenv import load_dotenv
load_dotenv()

from langchain_openai import ChatOpenAI
from langchain_core.tools import tool
from langchain.agents import create_agent

from tools import (
    descrever_tabelas,
    consultar_banco,
    resumo_ordens,
    oee_etapa,
    gargalos,
    alertas_materiais,
    sugerir_sequenciamento,
    relatorio_producao,
)


@tool
def descrever_tabelas_tool() -> str:
    """Retorna os CREATE TABLE de sqlite_master ordenados por nome da tabela.

    Exemplo de uso:
        >>> descrever_tabelas()
        '[{"nome": "apontamentos", "sql": "CREATE TABLE apontamentos(...)"}, ...]'
    """
    return descrever_tabelas()


@tool
def consultar_banco_tool(sql: str) -> str:
    """Executa uma consulta SELECT read-only e retorna colunas e linhas.

    Apenas comandos SELECT sao permitidos.

    Exemplo de uso:
        >>> consultar_banco("SELECT * FROM ordens_producao LIMIT 2")
        '{"colunas": ["id", "numero", ...], "linhas": [[1, "OP-0001", ...], ...]}'

    Argumentos:
        sql: comando SQL a ser executado (somente SELECT).
    """
    return consultar_banco(sql)


@tool
def resumo_ordens_tool(status: str | None = None, atrasadas: bool = False) -> str:
    """Lista ordens de producao com informacoes de progresso e prazo.

    Filtros opcionais:
        - status: filtra pelo status exato da OP no banco.
        - atrasadas: se True, retorna apenas OPs atrasadas (prazo < hoje
          e progresso < 100).

    Cada ordem retornada contem:
        numero, modelo, quantidade_planejada, prazo, dias_para_prazo,
        progresso_pct, status_calculado.

    Exemplo de uso:
        >>> resumo_ordens()
        '{"total": 12, "ordens": [...]}'
        >>> resumo_ordens(status="aberta", atrasadas=True)
        '{"total": 2, "ordens": [...]}'
    """
    return resumo_ordens(status=status, atrasadas=atrasadas)


@tool
def oee_etapa_tool(etapa: str, dias: int = 7) -> str:
    """Calcula OEE simplificado de uma etapa nos ultimos N dias.

    Metricas:
        - disponibilidade = 1 - (minutos de parada / (8*60*dias))
        - performance = soma quantidade_boa / (soma capacidade_hora * 8 * dias)
        - qualidade = soma quantidade_boa / (boa + refugo + retrabalho)
        - oee = disponibilidade * performance * qualidade

    Exemplo de uso:
        >>> oee_etapa("Costura")
        '{"etapa": "Costura", "disponibilidade": 0.95, ...}'

    Argumentos:
        etapa: nome da etapa (ex: "Costura", "Corte").
        dias: numero de dias para analisar (padrao 7).
    """
    return oee_etapa(etapa=etapa, dias=dias)


@tool
def gargalos_tool(dias: int = 7) -> str:
    """Identifica gargalos por etapa baseado em WIP, throughput e refugo.

    Para cada etapa calcula:
        - wip: soma (quantidade_prevista - quantidade_boa) das ordens_etapas
          em andamento (fim IS NULL).
        - throughput_dia: soma quantidade_boa dos apontamentos / dias.
        - refugo_pct: refugo / (boa + refugo + retrabalho) * 100.

    Retorna lista ordenada por WIM decrescente com ranking.

    Exemplo de uso:
        >>> gargalos()
        '[{"etapa": "Costura", "wip": 150, "throughput_dia": 20.5, ...}]'

    Argumentos:
        dias: periodo para calculo de throughput (padrao 7).
    """
    return gargalos(dias=dias)


@tool
def alertas_materiais_tool() -> str:
    """Identifica materiais em alerta.

    Um material entra em alerta se:
        - estoque_atual < ponto_reposicao, OU
        - estoque_atual < necessidade para OPs abertas (soma de
          quantidade_planejada * quantidade_por_par do BOM para OPs
          nao concluidas que usam o material).

    Risco:
        - alto: mais de 3 alertas
        - medio: 1 a 3 alertas
        - baixo: 0 alertas

    Exemplo de uso:
        >>> alertas_materiais()
        '{"alertas": [...], "risco": "alto"}'
    """
    return alertas_materiais()


@tool
def sugerir_sequenciamento_tool(limite: int = 5) -> str:
    """Propoe sequenciamento de OPs abertas (nao altera o banco).

    Ordena por: prioridade desc, prazo asc, material pronto (ok) desc.

    Para cada OP calcula risco_material:
        - "ok" se todos os materiais do BOM tem estoque suficiente.
        - "falta: <codigos>" caso contrario.

    Exemplo de uso:
        >>> sugerir_sequenciamento()
        '{"proposta": [...], "aviso": "Proposta para aprovacao humana; ..."}'

    Argumentos:
        limite: quantidade maxima de propostas (padrao 5).
    """
    return sugerir_sequenciamento(limite=limite)


@tool
def relatorio_producao_tool(dias: int = 7) -> str:
    """Relatorio agregado de producao nos ultimos N dias.

    Contem:
        - ops_atrasadas: contagem e lista de numeros.
        - oee_por_etapa: OEE de cada etapa (logica interna).
        - gargalo_principal: etapa com maior WIP.
        - top_motivos_refugo: top 3 motivos de refugo no periodo.
        - alertas_materiais: quantidade de alertas.

    Exemplo de uso:
        >>> relatorio_producao()
        '{"ops_atrasadas": {"contagem": 2, "numeros": [...]}, ...}'

    Argumentos:
        dias: periodo de analise (padrao 7).
    """
    return relatorio_producao(dias=dias)


# Lista das 8 ferramentas expostas ao agente.
TOOLS = [
    descrever_tabelas_tool,
    consultar_banco_tool,
    resumo_ordens_tool,
    oee_etapa_tool,
    gargalos_tool,
    alertas_materiais_tool,
    sugerir_sequenciamento_tool,
    relatorio_producao_tool,
]


model = ChatOpenAI(
    model=os.getenv("LLM_MODEL", "nvidia/nvidia/nemotron-3-super-120b-a12b"),
    base_url=os.getenv("LLM_BASE_URL", "http://localhost:20128/v1"),
    api_key=os.getenv("LLM_API_KEY"),
    temperature=0.2,
    max_tokens=4000,
)

SYSTEM_PROMPT = (
    "Voce e um analista de PCP de uma fabrica de calcados. "
    "Receba um objetivo do usuario e use as ferramentas disponiveis para "
    "investigar o banco antes de responder. Use apenas SELECT (read-only). "
    "Nunca invente numeros. "
    "Sugestoes de sequenciamento sao propostas para aprovacao humana — "
    "nunca altere o banco. Responda em Markdown com secoes (##), numeros "
    "reais dos dados e recomendacoes praticas."
)

agent = create_agent(model, tools=TOOLS, system_prompt=SYSTEM_PROMPT)


if __name__ == "__main__":
    pergunta = sys.argv[1] if len(sys.argv) > 1 else "Quais OPs estao atrasadas e por que?"
    result = agent.invoke({"messages": [{"role": "user", "content": pergunta}]})
    print(result["messages"][-1].content)

