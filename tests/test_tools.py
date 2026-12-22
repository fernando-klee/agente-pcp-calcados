#!/usr/bin/env python3
"""Testes para tools.py usando o banco real data/producao.db (sem mock)."""

import json
import sqlite3
from pathlib import Path

import pytest

# Caminho absoluto para o banco, conforme exigido
DB_PATH = Path(__file__).resolve().parent.parent / "data" / "producao.db"

# Skip se o banco nao existir
pytestmark = pytest.mark.skipif(
    not DB_PATH.exists(),
    reason=f"Banco nao encontrado em {DB_PATH}. Rode scripts/gerar_dados.py primeiro.",
)

# Importa as funcoes de tools.py (mesmo diretorio pai)
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools import (  # noqa: E402
    alertas_materiais,
    consultar_banco,
    descrever_tabelas,
    oee_etapa,
    sugerir_sequenciamento,
)


def _parse_json(retorno: str) -> dict:
    """Helper para parsear o retorno JSON das tools."""
    return json.loads(retorno)


class TestDescreverTabelas:
    def test_descrever_tabelas_contem_schema(self):
        resultado = descrever_tabelas()
        dados = _parse_json(resultado)
        # junta todos os sql para busca simplificada
        schemas = " ".join(item.get("sql", "") for item in dados)
        assert "CREATE TABLE ordens_producao" in schemas
        assert "CREATE TABLE apontamentos" in schemas


class TestConsultarBanco:
    def test_consultar_banco_select_retorna_json(self):
        resultado = consultar_banco("SELECT * FROM ordens_producao LIMIT 1")
        dados = _parse_json(resultado)
        assert "colunas" in dados
        assert "linhas" in dados
        assert len(dados["linhas"]) == 1

    def test_consultar_banco_drop_bloqueado(self):
        resultado = consultar_banco("DROP TABLE ordens_producao")
        dados = _parse_json(resultado)
        assert "erro" in dados
        assert "SELECT" in dados["erro"]


class TestOeeEtapa:
    def test_oee_entre_0_e_1(self):
        resultado = oee_etapa("Costura")
        dados = _parse_json(resultado)
        if "oee" in dados:
            assert 0 <= dados["oee"] <= 1
        # se tiver "erro", o teste aceita (sem dados no periodo)


class TestAlertasMateriais:
    def test_alertas_materiais_estrutura(self):
        resultado = alertas_materiais()
        dados = _parse_json(resultado)
        assert "alertas" in dados
        assert isinstance(dados["alertas"], list)
        assert "risco" in dados
        assert dados["risco"] in ("alto", "medio", "baixo")


class TestSequenciamento:
    def test_sequenciamento_nao_altera_banco(self):
        # Conta linhas antes via sqlite3 direto
        conn = sqlite3.connect(str(DB_PATH))
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM ordens_producao")
            antes = cur.fetchone()[0]
        finally:
            conn.close()

        # Chama a funcao de sequenciamento
        resultado = sugerir_sequenciamento()
        dados = _parse_json(resultado)

        # Conta linhas depois via sqlite3 direto
        conn = sqlite3.connect(str(DB_PATH))
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM ordens_producao")
            depois = cur.fetchone()[0]
        finally:
            conn.close()

        # Linhas devem ser iguais (nao altera o banco)
        assert antes == depois

        # JSON deve ter chave "proposta"
        assert "proposta" in dados

        # Resposta deve conter "aprovacao humana" ou "aprovacao humana" (case-insensitive)
        resposta_lower = resultado.lower()
        assert "aprovacao humana" in resposta_lower or "aprovação humana" in resposta_lower
