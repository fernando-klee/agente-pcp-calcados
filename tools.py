#!/usr/bin/env python3
"""Tools read-only para consulta ao banco de producao.db.

Todas as funcoes retornam string JSON (json.dumps com ensure_ascii=False).
Erros retornam JSON {"erro": "..."} e nunca levantam excecao.
"""

import sqlite3
import json
from pathlib import Path
from datetime import datetime, date, timedelta


DB_PATH = Path(__file__).resolve().parent / "data" / "producao.db"
DB_URI = DB_PATH.as_uri() + "?mode=ro"


def _connect():
    """Abre conexao sqlite3 em modo somente-leitura (URI mode=ro)."""
    conn = sqlite3.connect(DB_URI, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _prazo_date(prazo_str: object) -> date | None:
    """Converte string de prazo para date.

    Suporta dois formatos:
    - "%Y-%m-%d %H:%M:%S" (com hora)
    - "%Y-%m-%d" (somente data)

    Retorna None para:
    - String vazia.
    - Formato invalido.
    - Valor None.
    - Tipos inesperados.

    Exemplos de uso:
        >>> _prazo_date("2025-01-15 10:30:00")
        date(2025, 1, 15)
        >>> _prazo_date("2025-01-15")
        date(2025, 1, 15)
        >>> _prazo_date("")
        None
        >>> _prazo_date("invalido")
        None
        >>> _prazo_date(None)
        None
    """
    if prazo_str is None:
        return None
    if not isinstance(prazo_str, str):
        return None
    if prazo_str.strip() == "":
        return None
    try:
        return datetime.strptime(prazo_str, "%Y-%m-%d %H:%M:%S").date()
    except ValueError:
        try:
            return datetime.strptime(prazo_str, "%Y-%m-%d").date()
        except ValueError:
            return None


def descrever_tabelas() -> str:
    """Retorna os CREATE TABLE de sqlite_master ordenados por nome da tabela.

    Exemplo de uso:
        >>> descrever_tabelas()
        '[{"nome": "apontamentos", "sql": "CREATE TABLE apontamentos(...)"}, ...]'
    """
    conn = _connect()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT name, sql FROM sqlite_master "
            "WHERE type='table' ORDER BY name"
        )
        tabelas = [
            {"nome": row["name"], "sql": row["sql"]}
            for row in cur.fetchall()
        ]
        return json.dumps(tabelas, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"erro": str(e)}, ensure_ascii=False)
    finally:
        conn.close()


def consultar_banco(sql: str) -> str:
    """Executa uma consulta SELECT read-only e retorna colunas e linhas.

    Apenas comandos SELECT sao permitidos.

    Exemplo de uso:
        >>> consultar_banco("SELECT * FROM ordens_producao LIMIT 2")
        '{"colunas": ["id", "numero", ...], "linhas": [[1, "OP-0001", ...], ...]}'

    Argumentos:
        sql: comando SQL a ser executado (somente SELECT).
    """
    if not sql.strip().lower().startswith("select"):
        return json.dumps(
            {"erro": "Somente consultas SELECT sao permitidas"},
            ensure_ascii=False,
        )
    conn = _connect()
    try:
        cur = conn.cursor()
        cur.execute(sql)
        colunas = [desc[0] for desc in cur.description] if cur.description else []
        linhas = [list(row) for row in cur.fetchall()]
        return json.dumps(
            {"colunas": colunas, "linhas": linhas}, ensure_ascii=False
        )
    except Exception as e:
        return json.dumps({"erro": "Erro SQL: " + str(e)}, ensure_ascii=False)
    finally:
        conn.close()


def _progresso_op(cur, op_id: int) -> int:
    """Calcula o progresso percentual (arredondado) de uma OP."""
    cur.execute(
        """
        SELECT COALESCE(SUM(a.quantidade_boa), 0) AS total_boa
        FROM apontamentos a
        JOIN ordens_etapas oe ON a.ordem_etapa_id = oe.id
        WHERE oe.ordem_id = ?
        """,
        (op_id,),
    )
    total_boa = cur.fetchone()["total_boa"]
    cur.execute(
        "SELECT quantidade_planejada FROM ordens_producao WHERE id = ?",
        (op_id,),
    )
    qtd_planejada = cur.fetchone()["quantidade_planejada"]
    if qtd_planejada and qtd_planejada > 0:
        return round(total_boa / qtd_planejada * 100)
    return 0


def resumo_ordens(status: str | None = None, atrasadas: bool = False) -> str:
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
    conn = _connect()
    try:
        cur = conn.cursor()
        hoje = date.today()

        cur.execute(
            """
            SELECT op.id, op.numero, m.nome AS modelo,
                   op.quantidade_planejada, op.prazo, op.status
            FROM ordens_producao op
            JOIN modelos m ON op.modelo_id = m.id
            """
        )
        rows = cur.fetchall()

        ordens = []
        for row in rows:
            op_id = row["id"]
            progresso_pct = _progresso_op(cur, op_id)
            prazo_str = row["prazo"]
            prazo_d = _prazo_date(prazo_str)

            if prazo_d is None:
                # Data invalida: utiliza status armazenado e nao classifica como atrasada
                dias_para_prazo = None
                status_calculado = row["status"]
            else:
                dias_para_prazo = (prazo_d - hoje).days
                if prazo_d < hoje and progresso_pct < 100:
                    status_calculado = "atrasada"
                else:
                    status_calculado = row["status"]

            # Aplicar filtros
            if status is not None and row["status"] != status:
                continue
            if atrasadas and prazo_d is None:
                # Pula OPs com data de prazo invalida na filtragem de atrasadas
                continue
            if atrasadas and not (prazo_d is not None and prazo_d < hoje and progresso_pct < 100):
                continue

            ordens.append(
                {
                    "numero": row["numero"],
                    "modelo": row["modelo"],
                    "quantidade_planejada": row["quantidade_planejada"],
                    "prazo": prazo_str,
                    "dias_para_prazo": dias_para_prazo,
                    "progresso_pct": progresso_pct,
                    "status_calculado": status_calculado,
                }
            )

        return json.dumps(
            {"total": len(ordens), "ordens": ordens}, ensure_ascii=False
        )
    except Exception as e:
        return json.dumps({"erro": str(e)}, ensure_ascii=False)
    finally:
        conn.close()


def _oee_etapa_logic(etapa: str, dias: int) -> dict:
    """Logica interna de OEE simplificado (retorna dict, nao JSON).

    Usada por oee_etapa() e relatorio_producao().
    """
    conn = _connect()
    try:
        cur = conn.cursor()

        cur.execute("SELECT id FROM etapas WHERE nome = ?", (etapa,))
        row = cur.fetchone()
        if not row:
            return {"erro": "sem dados para a etapa " + etapa + " no período"}
        etapa_id = row["id"]

        agora = datetime.now()
        data_limite = (agora - timedelta(days=dias)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )

        # Maquinas da etapa
        cur.execute(
            "SELECT id, capacidade_hora FROM maquinas WHERE etapa_id = ?",
            (etapa_id,),
        )
        maquinas = cur.fetchall()
        maquina_ids = [m["id"] for m in maquinas]
        soma_capacidade = sum(m["capacidade_hora"] for m in maquinas)

        if not maquina_ids:
            return {"erro": "sem dados para a etapa " + etapa + " no período"}

        # Paradas no periodo (somente paradas finalizadas)
        minutos_parada = 0.0
        placeholders = ",".join(["?"] * len(maquina_ids))
        cur.execute(
            f"""
            SELECT inicio, fim FROM paradas
            WHERE maquina_id IN ({placeholders})
              AND fim IS NOT NULL AND inicio >= ?
            """,
            tuple(maquina_ids) + (data_limite,),
        )
        for p in cur.fetchall():
            inicio = datetime.strptime(p["inicio"], "%Y-%m-%d %H:%M:%S")
            fim = datetime.strptime(p["fim"], "%Y-%m-%d %H:%M:%S")
            minutos_parada += (fim - inicio).total_seconds() / 60.0

        # Apontamentos da etapa no periodo
        cur.execute(
            """
            SELECT a.quantidade_boa, a.refugo, a.retrabalho
            FROM apontamentos a
            JOIN ordens_etapas oe ON a.ordem_etapa_id = oe.id
            WHERE oe.etapa_id = ? AND a.data_hora >= ?
            """,
            (etapa_id, data_limite),
        )
        apontamentos = cur.fetchall()

        if not apontamentos:
            return {"erro": "sem dados para a etapa " + etapa + " no período"}

        soma_boa = sum(a["quantidade_boa"] for a in apontamentos)
        soma_refugo = sum(a["refugo"] for a in apontamentos)
        soma_retrabalho = sum(a["retrabalho"] for a in apontamentos)

        denominador_disp = 8 * 60 * dias
        disponibilidade = 1 - (minutos_parada / denominador_disp)

        denominador_perf = soma_capacidade * 8 * dias
        performance = (
            soma_boa / denominador_perf if denominador_perf > 0 else 0
        )

        total_qualidade = soma_boa + soma_refugo + soma_retrabalho
        qualidade = (
            soma_boa / total_qualidade if total_qualidade > 0 else 0
        )

        oee = disponibilidade * performance * qualidade

        return {
            "etapa": etapa,
            "disponibilidade": round(disponibilidade, 3),
            "performance": round(performance, 3),
            "qualidade": round(qualidade, 3),
            "oee": round(oee, 3),
            "observacao": (
                "OEE simplificado (disponibilidade * performance * qualidade); "
                "nao considera ociosidade planejada."
            ),
        }
    except Exception as e:
        return {"erro": str(e)}
    finally:
        conn.close()


def oee_etapa(etapa: str, dias: int = 7) -> str:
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
    resultado = _oee_etapa_logic(etapa, dias)
    return json.dumps(resultado, ensure_ascii=False)


def gargalos(dias: int = 7) -> str:
    """Identifica gargalos por etapa baseado em WIP, throughput e refugo.

    Para cada etapa calcula:
        - wip: soma (quantidade_prevista - quantidade_boa) das ordens_etapas
          em andamento (fim IS NULL).
        - throughput_dia: soma quantidade_boa dos apontamentos / dias.
        - refugo_pct: refugo / (boa + refugo + retrabalho) * 100.

    Retorna lista ordenada por WIP decrescente com ranking.

    Exemplo de uso:
        >>> gargalos()
        '[{"etapa": "Costura", "wip": 150, "throughput_dia": 20.5, ...}]'

    Argumentos:
        dias: periodo para calculo de throughput (padrao 7).
    """
    conn = _connect()
    try:
        cur = conn.cursor()
        agora = datetime.now()
        data_limite = (agora - timedelta(days=dias)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )

        cur.execute("SELECT id, nome FROM etapas ORDER BY ordem")
        etapas = cur.fetchall()

        resultados = []
        for etapa in etapas:
            etapa_id = etapa["id"]
            etapa_nome = etapa["nome"]

            # WIP: ordens_etapas em andamento (fim IS NULL)
            cur.execute(
                """
                SELECT oe.id, oe.quantidade_prevista
                FROM ordens_etapas oe
                WHERE oe.etapa_id = ? AND oe.fim IS NULL
                """,
                (etapa_id,),
            )
            oes_andamento = cur.fetchall()

            wip = 0
            for oe in oes_andamento:
                cur.execute(
                    "SELECT COALESCE(SUM(quantidade_boa), 0) AS total_boa "
                    "FROM apontamentos WHERE ordem_etapa_id = ?",
                    (oe["id"],),
                )
                total_boa = cur.fetchone()["total_boa"]
                wip += oe["quantidade_prevista"] - total_boa

            # Throughput_dia
            cur.execute(
                """
                SELECT COALESCE(SUM(a.quantidade_boa), 0) AS total_boa
                FROM apontamentos a
                JOIN ordens_etapas oe ON a.ordem_etapa_id = oe.id
                WHERE oe.etapa_id = ? AND a.data_hora >= ?
                """,
                (etapa_id, data_limite),
            )
            total_boa_periodo = cur.fetchone()["total_boa"]
            throughput_dia = total_boa_periodo / dias

            # Refugo_pct (todos os tempos da etapa)
            cur.execute(
                """
                SELECT COALESCE(SUM(a.quantidade_boa), 0) AS total_boa,
                       COALESCE(SUM(a.refugo), 0) AS total_refugo,
                       COALESCE(SUM(a.retrabalho), 0) AS total_retrabalho
                FROM apontamentos a
                JOIN ordens_etapas oe ON a.ordem_etapa_id = oe.id
                WHERE oe.etapa_id = ?
                """,
                (etapa_id,),
            )
            agg = cur.fetchone()
            total_boa_all = agg["total_boa"]
            total_refugo_all = agg["total_refugo"]
            total_retrabalho_all = agg["total_retrabalho"]
            total_geral = total_boa_all + total_refugo_all + total_retrabalho_all
            refugo_pct = (
                total_refugo_all / total_geral * 100 if total_geral > 0 else 0
            )

            resultados.append(
                {
                    "etapa": etapa_nome,
                    "wip": wip,
                    "throughput_dia": round(throughput_dia, 2),
                    "refugo_pct": round(refugo_pct, 2),
                }
            )

        # Ordenar por WIP decrescente
        resultados.sort(key=lambda x: x["wip"], reverse=True)

        # Adicionar ranking
        for i, item in enumerate(resultados):
            item["ranking"] = i + 1

        return json.dumps(resultados, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"erro": str(e)}, ensure_ascii=False)
    finally:
        conn.close()


def alertas_materiais() -> str:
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
    conn = _connect()
    try:
        cur = conn.cursor()

        cur.execute(
            "SELECT id, codigo, nome, estoque_atual, ponto_reposicao "
            "FROM materiais"
        )
        materiais = cur.fetchall()

        alertas = []
        for mat in materiais:
            mat_id = mat["id"]
            estoque_atual = mat["estoque_atual"]
            ponto_reposicao = mat["ponto_reposicao"]
            motivo_partes = []

            abaixo_reposicao = estoque_atual < ponto_reposicao

            # Necessidade para OPs abertas (nao concluidas)
            cur.execute(
                """
                SELECT op.quantidade_planejada, b.quantidade_por_par
                FROM ordens_producao op
                JOIN modelos m ON op.modelo_id = m.id
                JOIN bom b ON m.id = b.modelo_id
                WHERE b.material_id = ? AND op.status != 'concluida'
                """,
                (mat_id,),
            )
            ops_abertas = cur.fetchall()
            necessidade_ops = sum(
                op["quantidade_planejada"] * op["quantidade_por_par"]
                for op in ops_abertas
            )
            insuficiente_ops = estoque_atual < necessidade_ops

            if abaixo_reposicao:
                motivo_partes.append(
                    "estoque abaixo do ponto de reposicao (" + str(ponto_reposicao) + ")"
                )
            if insuficiente_ops:
                motivo_partes.append(
                    "insuficiente para OPs abertas (necessario: " + str(necessidade_ops) + ")"
                )

            if abaixo_reposicao or insuficiente_ops:
                alertas.append(
                    {
                        "codigo": mat["codigo"],
                        "nome": mat["nome"],
                        "estoque_atual": estoque_atual,
                        "ponto_reposicao": ponto_reposicao,
                        "necessidade_ops_abertas": round(necessidade_ops, 2),
                        "motivo": "; ".join(motivo_partes),
                    }
                )

        if len(alertas) > 3:
            risco = "alto"
        elif len(alertas) >= 1:
            risco = "medio"
        else:
            risco = "baixo"

        return json.dumps(
            {"alertas": alertas, "risco": risco}, ensure_ascii=False
        )
    except Exception as e:
        return json.dumps({"erro": str(e)}, ensure_ascii=False)
    finally:
        conn.close()


def sugerir_sequenciamento(limite: int = 5) -> str:
    """Propoe sequenciamento de OPs abertas (nao altera o banco).

    Ordena por: prioridade desc, prazo asc, material pronto (ok) desc.

    Para cada OP calcula risco_material:
        - "ok" se todos os materiais do BOM tem estoque suficiente.
        - "falta: <codigos>" caso contrario.

    Todas as propostas (validas ou invalidas) retornam dicionario com exatamente
    sete chaves: numero, modelo, prioridade, prazo, dias_para_prazo, motivo,
    risco_material.

    Ops com prazo invalido ficam no final da lista, com dias_para_prazo=None
    e risco_material calculado normalmente do estoque.

    Exemplo de uso:
        >>> sugerir_sequenciamento()
        '{"proposta": [...], "aviso": "Proposta para aprovacao humana; ..."}'

    Argumentos:
        limite: quantidade maxima de propostas (padrao 5).
    """
    conn = _connect()
    try:
        cur = conn.cursor()
        hoje = date.today()

        cur.execute(
            """
            SELECT op.id, op.numero, m.nome AS modelo, op.modelo_id,
                   op.quantidade_planejada, op.prazo, op.prioridade
            FROM ordens_producao op
            JOIN modelos m ON op.modelo_id = m.id
            WHERE op.status != 'concluida'
            """
        )
        ops = cur.fetchall()

        # Processar TODAS as OPs para dicionarios consistentes com 7 chaves
        propostas = []

        for op in ops:
            prazo_d = _prazo_date(op["prazo"])
            qtd_planejada = op["quantidade_planejada"]
            modelo_id = op["modelo_id"]

            cur.execute(
                '''SELECT m.codigo, m.estoque_atual, b.quantidade_por_par
                FROM bom b
                JOIN materiais m ON b.material_id = m.id
                WHERE b.modelo_id = ?''',
                (modelo_id,),
            )
            itens_bom = cur.fetchall()

            materiais_faltantes = []
            for item in itens_bom:
                necessario = qtd_planejada * item["quantidade_por_par"]
                if item["estoque_atual"] < necessario:
                    materiais_faltantes.append(item["codigo"])

            if materiais_faltantes:
                risco_material = "falta: " + ", ".join(materiais_faltantes)
            else:
                risco_material = "ok"

            if prazo_d is None:
                # Prazo invalido: estrutura completa, dias_para_prazo=None
                motivo = ("Material disponivel; prioridade e prazo nao validados, "
                          "analise humana necessaria." if risco_material == "ok"
                          else "Material insuficiente; prazo nao validado, analise humana necessaria.")
            else:
                # Prazo valido
                dias_para_prazo = (prazo_d - hoje).days
                if risco_material == "ok":
                    motivo = "Material disponivel; prioridade e prazo adequados."
                else:
                    motivo = "Material insuficiente; revisar antes de sequenciar."

            propostas.append(
                {
                    "numero": op["numero"],
                    "modelo": op["modelo"],
                    "prioridade": op["prioridade"],
                    "prazo": op["prazo"],
                    "dias_para_prazo": None if prazo_d is None else (prazo_d - hoje).days,
                    "motivo": motivo,
                    "risco_material": risco_material,
                }
            )

        # Ordenar usando a chave composta:
        # (dias_para_prazo is None, -prioridade, dias_para_prazo se nao for None senao 0, risco_material != 'ok')
        propostas.sort(
            key=lambda x: (
                x["dias_para_prazo"] is None,
                -x["prioridade"],
                x["dias_para_prazo"] if x["dias_para_prazo"] is not None else 0,
                x["risco_material"] != "ok",
            )
        )

        return json.dumps(
            {
                "proposta": propostas[:limite],
                "aviso": (
                    "Proposta para aprovacao humana; o agente nao altera o banco."
                ),
            },
            ensure_ascii=False,
        )
    except Exception as e:
        return json.dumps({"erro": str(e)}, ensure_ascii=False)
    finally:
        conn.close()


def relatorio_producao(dias: int = 7) -> str:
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
    conn = _connect()
    try:
        cur = conn.cursor()
        hoje = date.today()

        # --- OPs atrasadas ---
        cur.execute(
            """
            SELECT op.id, op.numero, op.prazo, op.quantidade_planejada
            FROM ordens_producao op
            """
        )
        ops = cur.fetchall()
        ops_atrasadas_numeros = []
        for op in ops:
            progresso_pct = _progresso_op(cur, op["id"])
            prazo_str = op["prazo"]
            prazo_d = _prazo_date(prazo_str)

            # So conta como atrasada se prazo for valido
            if prazo_d is not None and prazo_d < hoje and progresso_pct < 100:
                ops_atrasadas_numeros.append(op["numero"])

        # --- OEE por etapa (logica interna, nao subprocesso) ---
        cur.execute("SELECT nome FROM etapas ORDER BY ordem")
        etapas = cur.fetchall()
        oee_por_etapa = {}
        for etapa in etapas:
            oee_por_etapa[etapa["nome"]] = _oee_etapa_logic(
                etapa["nome"], dias
            )

        # --- Gargalo principal (maior WIP) ---
        agora = datetime.now()
        data_limite = (agora - timedelta(days=dias)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        max_wip = -1
        gargalo_principal = None
        cur.execute("SELECT id, nome FROM etapas ORDER BY ordem")
        etapas_com_id = cur.fetchall()
        for etapa in etapas_com_id:
            etapa_id = etapa["id"]
            etapa_nome = etapa["nome"]
            cur.execute(
                """
                SELECT oe.id, oe.quantidade_prevista
                FROM ordens_etapas oe
                WHERE oe.etapa_id = ? AND oe.fim IS NULL
                """,
                (etapa_id,),
            )
            oes_andamento = cur.fetchall()
            wip = 0
            for oe in oes_andamento:
                cur.execute(
                    "SELECT COALESCE(SUM(quantidade_boa), 0) AS total_boa "
                    "FROM apontamentos WHERE ordem_etapa_id = ?",
                    (oe["id"],),
                )
                total_boa = cur.fetchone()["total_boa"]
                wip += oe["quantidade_prevista"] - total_boa
            if wip > max_wip:
                max_wip = wip
                gargalo_principal = etapa_nome

        # --- Top 3 motivos de refugo ---
        cur.execute(
            """
            SELECT motivo_refugo, COUNT(*) AS qtd
            FROM apontamentos
            WHERE motivo_refugo IS NOT NULL AND data_hora >= ?
            GROUP BY motivo_refugo
            ORDER BY qtd DESC
            LIMIT 3
            """,
            (data_limite,),
        )
        top_refugo = [
            {"motivo": r["motivo_refugo"], "qtd": r["qtd"]}
            for r in cur.fetchall()
        ]

        # --- Alertas de material ---
        alertas_result = json.loads(alertas_materiais())
        qtd_alertas = len(alertas_result.get("alertas", []))

        return json.dumps(
            {
                "ops_atrasadas": {
                    "contagem": len(ops_atrasadas_numeros),
                    "numeros": ops_atrasadas_numeros,
                },
                "oee_por_etapa": oee_por_etapa,
                "gargalo_principal": gargalo_principal,
                "top_motivos_refugo": top_refugo,
                "alertas_materiais": qtd_alertas,
            },
            ensure_ascii=False,
        )
    except Exception as e:
        return json.dumps({"erro": str(e)}, ensure_ascii=False)
    finally:
        conn.close()


if __name__ == "__main__":
    for nome, resultado in [
        ("descrever_tabelas", descrever_tabelas()),
        ("consultar_banco", consultar_banco("SELECT * FROM ordens_producao LIMIT 2")),
        ("resumo_ordens", resumo_ordens()),
        ("oee_etapa", oee_etapa("Costura")),
        ("gargalos", gargalos()),
        ("alertas_materiais", alertas_materiais()),
        ("sugerir_sequenciamento", sugerir_sequenciamento()),
        ("relatorio_producao", relatorio_producao()),
    ]:
        print(f"\n=== {nome} ===")
        print(resultado[:300])