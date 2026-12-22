#!/usr/bin/env python3
"""App Chainlit para o agente PCP (Planejamento e Controle da Producao)."""

import chainlit as cl
from langchain_core.messages import HumanMessage, AIMessage

try:
    from agent import agent, SYSTEM_PROMPT  # noqa: F401
except ImportError:  # pragma: no cover
    from agent import agent  # type: ignore
    SYSTEM_PROMPT = (
        "Voce e um analista de PCP de uma fabrica de calcados. "
        "Use apenas consultas read-only. Propostas para aprovacao humana."
    )


@cl.set_starters
def starters():
    return [
        cl.Starter(
            label="OPs atrasadas",
            message="Quais OPs estao atrasadas e por que?",
        ),
        cl.Starter(
            label="Gargalo e OEE",
            message="Qual etapa e o gargalo esta semana? Mostre o OEE.",
        ),
        cl.Starter(
            label="Risco de material",
            message="Tem risco de falta de material para as OPs abertas?",
        ),
        cl.Starter(
            label="Sequenciamento",
            message="Sugira a sequencia de producao para os proximos 5 dias.",
        ),
        cl.Starter(
            label="Relatorio 7 dias",
            message="Gere o relatorio de producao dos ultimos 7 dias.",
        ),
    ]


@cl.on_chat_start
async def on_chat_start():
    cl.user_session.set("history", [])
    await cl.Message(
        content=(
            "Olá! Sou o agente de PCP (Planejamento e Controle da Produção) "
            "para a fábrica de calçados.\n\n"
            "Posso analisar OPs, OEE, gargalos, materiais e sugerir "
            "sequenciamento de produção.\n"
            "Todas as consultas são **somente-leitura (read-only)**. "
            "Qualquer proposta de sequenciamento ou alteração precisa de "
            "**aprovação humana** antes de ser aplicada.\n\n"
            "Escolha uma das perguntas rápidas abaixo ou digite a sua."
        )
    ).send()


@cl.on_message
async def on_message(message: cl.Message):
    history = cl.user_session.get("history") or []
    messages = history + [HumanMessage(content=message.content)]

    callbacks = []
    if hasattr(cl, "LangchainCallbackHandler"):
        callbacks = [cl.LangchainCallbackHandler()]

    result = await agent.ainvoke(
        {"messages": messages},
        config={"callbacks": callbacks},
    )

    final = result["messages"][-1].content
    cl.user_session.set("history", result["messages"])
    await cl.Message(content=final).send()