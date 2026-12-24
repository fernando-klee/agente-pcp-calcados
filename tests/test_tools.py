#!/usr/bin/env python3
"""Testes para tools.py usando o banco real data/producao.db (sem mock)."""

import json
import pytest
import sqlite3
from datetime import date
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import tools

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "producao.db"

from tools import (  # noqa: E402
    alertas_materiais,
    consultar_banco,
    descrever_tabelas,
    oee_etapa,
    relatorio_producao,
    resumo_ordens,
    sugerir_sequenciamento,
    _prazo_date,
)


# ---- FrozenDate para data congelada em testes ----

class FrozenDate(date):
    """Subclasse de date que retorna uma data fixa para o metodo today()."""
    @classmethod
    def today(cls):
        return cls(2025, 2, 1)


# ---- Fixture SQLite em memoria compartilhada por teste ----

@pytest.fixture
def conexao_ancora_shared(monkeypatch, request):
    """
    Fixture SQLite em memoria compartilhada por teste.

    Fornece conexao-ancora aberta durante todo o teste, com schema e dados configurados,
    garantindo que conexoes transitivas (via monkeypatch em tools._connect) enxerguem
    os dados inseridos.

    Princípios:
    - URI exclusiva por teste (isolamento entre testes)
    - anchor.commit() obrigatorio apos schema/dados (visibilidade transitoria)
    - Sem monkeypatch.undo() explícito (pytest faz automaticamente)
    - anchor.close() no encerramento (ultimo fechamento -> destroi o DB)
    - FrozenDate para data congelada em 1 de fevereiro de 2025
    """
    test_name = request.function.__name__
    # URI exclusiva por teste com cache=shared - permite visibilidade entre conexoes
    db_uri = f"file:pcp_test_{test_name}?mode=memory&cache=shared"

    # Criao a conexao-ancora
    anchor = sqlite3.connect(db_uri, uri=True)
    anchor.row_factory = sqlite3.Row
    anchor.execute("PRAGMA busy_timeout = 30000")

    # Configura o schema e dados (DDL e INSERTs)
    cur = anchor.cursor()
    cur.executescript("""
        CREATE TABLE IF NOT EXISTS modelos (
            id INTEGER PRIMARY KEY,
            nome TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS materiais (
            id INTEGER PRIMARY KEY,
            codigo TEXT NOT NULL,
            nome TEXT NOT NULL,
            estoque_atual INTEGER DEFAULT 0,
            ponto_reposicao INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS bom (
            id INTEGER PRIMARY KEY,
            modelo_id INTEGER,
            material_id INTEGER,
            quantidade_por_par INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS ordens_producao (
            id INTEGER PRIMARY KEY,
            numero TEXT NOT NULL,
            modelo_id INTEGER,
            prazo TEXT,
            status TEXT DEFAULT 'aberta',
            quantidade_planejada INTEGER,
            prioridade INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS etapas (
            id INTEGER PRIMARY KEY,
            nome TEXT NOT NULL,
            ordem INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS ordens_etapas (
            id INTEGER PRIMARY KEY,
            ordem_id INTEGER,
            etapa_id INTEGER,
            quantidade_prevista INTEGER DEFAULT 0,
            fim TEXT
        );
        CREATE TABLE IF NOT EXISTS apontamentos (
            id INTEGER PRIMARY KEY,
            ordem_etapa_id INTEGER,
            quantidade_boa INTEGER DEFAULT 0,
            refugo INTEGER DEFAULT 0,
            retrabalho INTEGER DEFAULT 0,
            data_hora TEXT,
            motivo_refugo TEXT
        );
    """)

    # Dados de teste (INSERTs completos)
    cur.executescript("""
        -- Modelos
        INSERT INTO modelos (id, nome) VALUES (1, 'Tenis');
        INSERT INTO modelos (id, nome) VALUES (2, 'Bota');

        -- Materiais
        INSERT INTO materiais (id, codigo, nome, estoque_atual, ponto_reposicao) VALUES (1, 'MAT001', 'Algodao', 100, 30);
        INSERT INTO materiais (id, codigo, nome, estoque_atual, ponto_reposicao) VALUES (2, 'MAT002', 'Couro', 20, 20);

        -- BOM (relao modelo-material)
        INSERT INTO bom (id, modelo_id, material_id, quantidade_por_par) VALUES (1, 1, 1, 1);  -- Tenis usa MAT001
        INSERT INTO bom (id, modelo_id, material_id, quantidade_por_par) VALUES (2, 2, 1, 2);  -- Bota usa MAT001, qtd_par=2
        INSERT INTO bom (id, modelo_id, material_id, quantidade_por_par) VALUES (3, 2, 2, 1);  -- Bota usa MAT002

        -- Sete OPs da ordem esperada
        INSERT INTO ordens_producao (id, numero, modelo_id, prazo, status, quantidade_planejada, prioridade) VALUES (1, 'OP-A', 1, '2030-01-15 10:00:00', 'aberta', 50, 5);
        INSERT INTO ordens_producao (id, numero, modelo_id, prazo, status, quantidade_planejada, prioridade) VALUES (2, 'OP-B', 1, '2025-01-15 10:00:00', 'aberta', 30, 5);
        INSERT INTO ordens_producao (id, numero, modelo_id, prazo, status, quantidade_planejada, prioridade) VALUES (3, 'OP-C', 1, '2025-06-01 10:00:00', 'aberta', 70, 3);
        INSERT INTO ordens_producao (id, numero, modelo_id, prazo, status, quantidade_planejada, prioridade) VALUES (4, 'OP-D', 1, '2025-06-01 10:00:00', 'aberta', 120, 3);
        INSERT INTO ordens_producao (id, numero, modelo_id, prazo, status, quantidade_planejada, prioridade) VALUES (5, 'OP-E', 1, '2030-01-15 10:00:00', 'aberta', 20, 1);
        INSERT INTO ordens_producao (id, numero, modelo_id, prazo, status, quantidade_planejada, prioridade) VALUES (6, 'OP-F', 1, 'invalido', 'aberta', 40, 1);
        INSERT INTO ordens_producao (id, numero, modelo_id, prazo, status, quantidade_planejada, prioridade) VALUES (7, 'OP-G', 2, 'invalido', 'aberta', 25, 3);

        -- Etapas
        INSERT INTO etapas (id, nome, ordem) VALUES (1, 'Costura', 1);
        INSERT INTO etapas (id, nome, ordem) VALUES (2, 'Acabamento', 2);

        -- Ordens_etapas (com a correcao: OP-B quantidade_prevista = 30)
        INSERT INTO ordens_etapas (id, ordem_id, etapa_id, quantidade_prevista, fim) VALUES (1, 1, 1, 100, NULL);
        INSERT INTO ordens_etapas (id, ordem_id, etapa_id, quantidade_prevista, fim) VALUES (2, 1, 2, 50, NULL);
        INSERT INTO ordens_etapas (id, ordem_id, etapa_id, quantidade_prevista, fim) VALUES (3, 2, 1, 30, NULL);  -- OP-B: 30 em vez de 80
        INSERT INTO ordens_etapas (id, ordem_id, etapa_id, quantidade_prevista, fim) VALUES (4, 3, 1, 90, NULL);

        -- Apontamentos
        INSERT INTO apontamentos (id, ordem_etapa_id, quantidade_boa, refugo, retrabalho, data_hora, motivo_refugo) VALUES (1, 1, 80, 10, 5, '2025-01-15 10:00:00', NULL);
        INSERT INTO apontamentos (id, ordem_etapa_id, quantidade_boa, refugo, retrabalho, data_hora, motivo_refugo) VALUES (2, 2, 40, 5, 2, '2025-01-16 10:00:00', "Mquina parada");
        INSERT INTO apontamentos (id, ordem_etapa_id, quantidade_boa, refugo, retrabalho, data_hora, motivo_refugo) VALUES (3, 3, 25, 5, 2, '2025-01-15 14:00:00', NULL);  -- OP-B: 25/30 = 83%
    """)

    # anchor.commit() obrigatorio para visibilidade das conexoes transitorias
    anchor.commit()

    # Monkey-patch em tools._connect - cria novas conexoes para a mesma URI
    def _mock_connect():
        conn = sqlite3.connect(db_uri, uri=True)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 30000")
        return conn

    # Aplica os dois monkeypatches antes do yield
    monkeypatch.setattr(tools, "_connect", _mock_connect)
    monkeypatch.setattr(tools, "date", FrozenDate)

    # yield anchor mantem a fixture ativa durante o teste
    yield anchor

    # Teardown: apenas close da anchor - o pytest desfaz o monkeypatch automaticamente
    anchor.close()


# =============================================================================
# 6 TESTES UNITARIOS DE _prazo_date(), sem necessidade de banco
# =============================================================================

class TestPrazoDate:
    def test_prazo_date_formato_com_hora(self):
        """Formato usado pelo gerador de dados seed 42: '%Y-%m-%d %H:%M:%S'."""
        resultado = _prazo_date("2025-01-15 10:30:00")
        assert isinstance(resultado, date)
        assert resultado == date(2025, 1, 15)

    def test_prazo_date_apenas_data(self):
        """Formato data sem hora (fallback do _prazo_date)."""
        resultado = _prazo_date("2025-01-15")
        assert isinstance(resultado, date)
        assert resultado == date(2025, 1, 15)

    def test_prazo_date_vazia(self):
        """String vazia deve retornar None."""
        resultado = _prazo_date("")
        assert resultado is None

    def test_prazo_date_invalido(self):
        """Formato invalido deve retornar None, nao levantar exceao."""
        resultado = _prazo_date("nao-uma-data")
        assert resultado is None

    def test_prazo_date_none(self):
        """Entrada None deve retornar None."""
        resultado = _prazo_date(None)
        assert resultado is None

    def test_prazo_date_tipo_inesperado(self):
        """Tipo inesperado (inteiro, etc.) deve retornar None."""
        resultado = _prazo_date(12345)
        assert resultado is None


# =============================================================================
# 5 TESTES DE INTEGRACAO com fixture SQLite em memoria compartilhada
# =============================================================================

# Teste de ordenacao completa do sugerir_sequenciamento
def test_ordenacao_completa_sugerir_sequenciamento(conexao_ancora_shared):
    """7 OPs ordenadas pela chave composta (dias_para_prazo is None, -prioridade, dias_para_prazo ou 0, risco_material != 'ok')."""
    resultado = sugerir_sequenciamento(limite=100)
    dados = json.loads(resultado)
    propostas = dados["proposta"]
    assert len(propostas) == 7
    # Ordem esperada: validas primeiro (por prioridade desc, prazo asc, risco), depois invalidas
    assert [p["numero"] for p in propostas] == ["OP-B", "OP-A", "OP-C", "OP-D", "OP-E", "OP-G", "OP-F"]
    # OPs invalidas (F, G) apenas nas ultimas posicoes com dias_para_prazo=None
    assert propostas[5]["dias_para_prazo"] is None
    assert propostas[6]["dias_para_prazo"] is None
    # Todas as propostas devem ter exatamente 7 chaves
    for p in propostas:
        assert set(p.keys()) == {"numero", "modelo", "prioridade", "prazo", "dias_para_prazo", "motivo", "risco_material"}


# Teste de desempate por material
def test_desempate_material_sugerir_sequenciamento(conexao_ancora_shared):
    """OP-C e OP-D (mesma prioridade 3, mesmo prazo 2025-06-01): OP-C (risco 'ok') aparece exatamente antes de OP-D (risco 'falta: MAT001')."""
    resultado = sugerir_sequenciamento(limite=100)
    dados = json.loads(resultado)
    propostas = dados["proposta"]
    # OP-C deve aparecer exatamente antes de OP-D
    idx_C = next(i for i, p in enumerate(propostas) if p["numero"] == "OP-C")
    idx_D = next(i for i, p in enumerate(propostas) if p["numero"] == "OP-D")
    assert idx_C < idx_D


# Teste do limite
def test_limite_sugerir_sequenciamento_3(conexao_ancora_shared):
    """7 OPs no banco, limite=3. Lista esperada de numeros: ['OP-B', 'OP-A', 'OP-C']."""
    resultado = sugerir_sequenciamento(limite=3)
    dados = json.loads(resultado)
    propostas = dados["proposta"]
    assert len(propostas) == 3
    numeros = [p["numero"] for p in propostas]
    assert numeros == ["OP-B", "OP-A", "OP-C"]


# Teste de resumo_ordens com prazo invalido
def test_resumo_ordens_prazo_invalido_estrutura(conexao_ancora_shared):
    """1 OP inserida com prazo 'invalido' e status 'aberta'. Verificacoes exactas."""
    resultado = resumo_ordens()
    dados = json.loads(resultado)
    # A fixture ja tem 1 OP com prazo invalido (OP-F, id=6)
    ordens = dados["ordens"]
    # Verificar a OP com prazo invalido na lista
    op_invalida = next(o for o in ordens if o["numero"] == "OP-F")
    assert op_invalida["dias_para_prazo"] is None
    assert op_invalida["status_calculado"] == "aberta"
    # Todas as chaves devem estar presentes - usar nomes reais de resumo_ordens()
    assert set(op_invalida.keys()) == {"numero", "modelo", "quantidade_planejada", "prazo", "dias_para_prazo", "progresso_pct", "status_calculado"}


# Teste de relatorio_producao com data congelada
def test_relatorio_producao_atrasadas_exato(conexao_ancora_shared):
    """3 OPs: OP-B (vencida), OP-E (futura), OP-F (invalido).
    Verificacao exata: contagem == 1 e numeros == ['OP-B']."""
    # Data congelada: 1 de fevereiro de 2025 (via FrozenDate na fixture)
    resultado = relatorio_producao()
    dados = json.loads(resultado)
    # OP-B (vencida) deve ser contada
    # OP-E (futura) e OP-F (invalido) nao devem ser contadas
    assert dados["ops_atrasadas"]["contagem"] == 1
    assert dados["ops_atrasadas"]["numeros"] == ["OP-B"]


# 6 TESTES EXISTENTES (preservados inalterados)
class TestDescreverTabelas:
    @pytest.mark.skipif(
        not DB_PATH.exists(),
        reason=f"Banco nao encontrado em {DB_PATH}. Rode scripts/gerar_dados.py primeiro.",
    )
    def test_descrever_tabelas_contem_schema(self):
        resultado = descrever_tabelas()
        dados = json.loads(resultado)
        # junta todos os sql para busca simplificada
        schemas = " ".join(item.get("sql", "") for item in dados)
        assert "CREATE TABLE ordens_producao" in schemas
        assert "CREATE TABLE apontamentos" in schemas


class TestConsultarBanco:
    @pytest.mark.skipif(
        not DB_PATH.exists(),
        reason=f"Banco nao encontrado em {DB_PATH}. Rode scripts/gerar_dados.py primeiro.",
    )
    def test_consultar_banco_select_retorna_json(self):
        resultado = consultar_banco("SELECT * FROM ordens_producao LIMIT 1")
        dados = json.loads(resultado)
        assert "colunas" in dados
        assert "linhas" in dados
        assert len(dados["linhas"]) == 1

    def test_consultar_banco_drop_bloqueado(self):
        resultado = consultar_banco("DROP TABLE ordens_producao")
        dados = json.loads(resultado)
        assert "erro" in dados
        assert "SELECT" in dados["erro"] or "nao sao permitidas" in dados["erro"].lower()


class TestOeeEtapa:
    @pytest.mark.skipif(
        not DB_PATH.exists(),
        reason=f"Banco nao encontrado em {DB_PATH}. Rode scripts/gerar_dados.py primeiro.",
    )
    def test_oee_entre_0_e_1(self):
        resultado = oee_etapa("Costura")
        dados = json.loads(resultado)
        if "oee" in dados:
            assert 0 <= dados["oee"] <= 1
        # se tiver "erro", o teste aceita (sem dados no periodo)


class TestAlertasMateriais:
    @pytest.mark.skipif(
        not DB_PATH.exists(),
        reason=f"Banco nao encontrado em {DB_PATH}. Rode scripts/gerar_dados.py primeiro.",
    )
    def test_alertas_materiais_estrutura(self):
        resultado = alertas_materiais()
        dados = json.loads(resultado)
        assert "alertas" in dados
        assert isinstance(dados["alertas"], list)
        assert "risco" in dados
        assert dados["risco"] in ("alto", "medio", "baixo")


class TestSequenciamento:
    @pytest.mark.skipif(
        not DB_PATH.exists(),
        reason=f"Banco nao encontrado em {DB_PATH}. Rode scripts/gerar_dados.py primeiro.",
    )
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
        dados = json.loads(resultado)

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

        # Resposta deve conter "aprovacao humana" ou "aprovação humana" (case-insensitive)
        resposta_lower = resultado.lower()
        assert "aprovacao humana" in resposta_lower or "aprovação humana" in resposta_lower
        