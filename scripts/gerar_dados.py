#!/usr/bin/env python3
import sqlite3, random, os, datetime
random.seed(42)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "..", "data", "producao.db")
DB_PATH = os.path.abspath(DB_PATH)

SCHEMA = """
CREATE TABLE etapas(id INTEGER PRIMARY KEY, nome TEXT, ordem INTEGER);
CREATE TABLE maquinas(id INTEGER PRIMARY KEY, nome TEXT, etapa_id INTEGER, capacidade_hora INTEGER);
CREATE TABLE modelos(id INTEGER PRIMARY KEY, codigo TEXT UNIQUE, nome TEXT, linha TEXT, colecao TEXT);
CREATE TABLE ordens_producao(id INTEGER PRIMARY KEY, numero TEXT, modelo_id INTEGER, quantidade_planejada INTEGER, data_abertura TEXT, prazo TEXT, prioridade INTEGER, status TEXT);
CREATE TABLE ordens_etapas(id INTEGER PRIMARY KEY, ordem_id INTEGER, etapa_id INTEGER, sequencia INTEGER, quantidade_prevista INTEGER, inicio TEXT, fim TEXT, maquina_id INTEGER);
CREATE TABLE apontamentos(id INTEGER PRIMARY KEY, ordem_etapa_id INTEGER, data_hora TEXT, quantidade_boa INTEGER, refugo INTEGER, retrabalho INTEGER, operador TEXT, motivo_refugo TEXT);
CREATE TABLE paradas(id INTEGER PRIMARY KEY, maquina_id INTEGER, inicio TEXT, fim TEXT, motivo TEXT);
CREATE TABLE materiais(id INTEGER PRIMARY KEY, codigo TEXT, nome TEXT, unidade TEXT, estoque_atual INTEGER, ponto_reposicao INTEGER, lead_time_dias INTEGER);
CREATE TABLE bom(id INTEGER PRIMARY KEY, modelo_id INTEGER, material_id INTEGER, quantidade_por_par REAL);
"""

def main():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # CRIAR TODAS AS TABELAS PRIMEIRO
    cur.executescript(SCHEMA)

    # etapas
    for nome, ordem in [("Corte",1),("Costura",2),("Montagem",3),("Acabamento",4),("Embalagem",5)]:
        cur.execute("INSERT INTO etapas(nome, ordem) VALUES (?,?)", (nome, ordem))

    # maquinas
    for nome, et, cap in [("M-Corte-01",1,100),("M-Custo-01",2,80),("M-Monta-01",3,120),("M-Acab-01",4,90),("M-Emb-01",5,110),("M-Custo-02",2,75)]:
        cur.execute("INSERT INTO maquinas(nome, etapa_id, capacidade_hora) VALUES (?,?,?)", (nome, et, cap))

    # modelos
    for codigo, nome, linha, colecao in [("SND001","Sandalia Praia","Linha Leve","Verao"),("TEN001","Tenis Runner","Linha Esportiva","Outono/Inverno"),("BOT001","Bota Inverno","Linha Premium","Inverno")]:
        cur.execute("INSERT INTO modelos(codigo, nome, linha, colecao) VALUES (?,?,?,?)", (codigo, nome, linha, colecao))

    now = datetime.datetime.now()
    ops_dados = []
    # 4 OPs com prazo vencido
    for i in range(4):
        num = f"OP-P-{2024+i:04d}"
        abertura = (now - datetime.timedelta(days=365+i*7, hours=8)).strftime("%Y-%m-%d %H:%M:%S")
        prazo = (now - datetime.timedelta(days=365+i*7+10, hours=8)).strftime("%Y-%m-%d %H:%M:%S")
        prior = random.choice([1,2,3])
        if i < 2: st = "concluida"
        elif i == 3: st = "aberta"
        else: st = "em_producao"
        md = i % 3
        qtd = random.randint(50,200)
        ops_dados.append((num, md+1, qtd, abertura, prazo, prior, st))
    # 8 OPs com prazo futuro
    for i in range(8):
        num = f"OP-F-{2025+i:04d}"
        abertura = (now + datetime.timedelta(days=i, hours=8)).strftime("%Y-%m-%d %H:%M:%S")
        prazo_dias = random.randint(1,10)
        prazo = (now + datetime.timedelta(days=prazo_dias, hours=8)).strftime("%Y-%m-%d %H:%M:%S")
        prior = random.choice([1,2,3])
        st = "aberta"
        md = i % 3
        qtd = random.randint(50,200)
        ops_dados.append((num, md+1, qtd, abertura, prazo, prior, st))
    random.shuffle(ops_dados)
    for num, mid, q, ab, pra, pri, st in ops_dados:
        cur.execute("INSERT INTO ordens_producao (numero, modelo_id, quantidade_planejada, data_abertura, prazo, prioridade, status) VALUES (?,?,?,?,?,?,?)", (num, mid, q, ab, pra, pri, st))

    # ORDENS_ETAPAS
    cur.execute("SELECT id, modelo_id, quantidade_planejada, status FROM ordens_producao ORDER BY id")
    ops = cur.fetchall()
    for op_id, mid, qpd, status in ops:
        for seq in range(1,6):
            et_id = seq
            qprev = int(qpd * random.uniform(0.8,1.0))
            if status == "concluida":
                inp_d = random.randint(0,20); inp_h = random.randint(0,23)
                inicio = (now - datetime.timedelta(days=inp_d, hours=inp_h)).strftime("%Y-%m-%d %H:%M:%S")
                fim_d = random.randint(1,10); fim_h = random.randint(1,8)
                fim = (now + datetime.timedelta(days=fim_d, hours=fim_h)).strftime("%Y-%m-%d %H:%M:%S")
                if fim <= inicio: fim = (now + datetime.timedelta(days=5, hours=2)).strftime("%Y-%m-%d %H:%M:%S")
            else:
                if random.random() < 0.7:
                    inp_d = random.randint(0,10); inp_h = random.randint(0,23)
                    inicio = (now - datetime.timedelta(days=inp_d, hours=inp_h)).strftime("%Y-%m-%d %H:%M:%S")
                else:
                    inicio = None
                fim = None
            cur.execute("SELECT id FROM maquinas WHERE etapa_id = ? LIMIT 1", (et_id,))
            row = cur.fetchone()
            maq = row[0] if row else None
            cur.execute("INSERT INTO ordens_etapas (ordem_id, etapa_id, sequencia, quantidade_prevista, inicio, fim, maquina_id) VALUES (?,?,?,?,?,?,?)", (op_id, et_id, seq, qprev, inicio, fim, maq))

    # ---- Apontamentos (~120) ------------------------------------------------
    motivos = ["costura torta", "cola fraca", "corte irregular", "mancha", "descolamento"]
    operadores = ["Marcos", "Ana", "Carlos", "Laura", "Pedro"]

    # Junta ordens_etapas com ordens_producao para saber o progresso-alvo
    cur.execute("""
        SELECT oe.id, oe.ordem_id, op.quantidade_planejada, op.status
        FROM ordens_etapas oe
        JOIN ordens_producao op ON op.id = oe.ordem_id
        ORDER BY oe.id
    """)
    oes_info = cur.fetchall()

    # Agrupa por OP
    from collections import defaultdict
    op_to_oes = defaultdict(list)
    for oe_id, op_id, qpd, status in oes_info:
        op_to_oes[op_id].append((oe_id, qpd, status))

    for op_id, items in op_to_oes.items():
        qpd = items[0][1]
        status = items[0][2]
        if status == "concluida":
            target_pct = 1.0
        elif status == "em_producao":
            target_pct = random.uniform(0.4, 0.8)
        else:  # aberta
            target_pct = random.uniform(0.1, 0.5)

        target_total = int(qpd * target_pct)
        per_oe = target_total // len(items) if items else 0

        for oe_id, _, _ in items:
            qb = max(0, per_oe + random.randint(-3, 3))
            if qb == 0:
                continue
            rf = int(qb * random.uniform(0, 0.08))
            rt = random.randint(0, 3)
            dt = now - datetime.timedelta(
                days=random.randint(0, 29),
                hours=random.randint(0, 23),
                minutes=random.randint(0, 59),
            )
            cur.execute(
                "INSERT INTO apontamentos "
                "(ordem_etapa_id, data_hora, quantidade_boa, refugo, retrabalho, operador, motivo_refugo) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (oe_id,
                 dt.strftime("%Y-%m-%d %H:%M:%S"),
                 qb, rf, rt,
                 random.choice(operadores),
                 random.choice(motivos)),
            )

    # PARADAS (~10)
    mp = ["manutencao","falta de material","troca de linha","setup"]
    for i in range(10):
        mid = random.randint(1,6)
        d_a = random.randint(0,25); h_a = random.randint(0,23)
        dh = random.randint(1,8); dm = random.randint(0,59)
        di = now - datetime.timedelta(days=d_a, hours=h_a)
        df = di + datetime.timedelta(hours=dh, minutes=dm)
        inc = di.strftime("%Y-%m-%d %H:%M:%S")
        fim = df.strftime("%Y-%m-%d %H:%M:%S")
        mot = random.choice(mp)
        cur.execute("INSERT INTO paradas (maquina_id, inicio, fim, motivo) VALUES (?,?,?,?)", (mid, inc, fim, mot))

    # MATERIAIS (8)
    mat_d = [("MAT001","Couro Sintetico","unidade",150,200,10),("MAT002","Linha","rolo",30,50,5),("MAT003","Cola","galao",12,20,7),("MAT004","Solado","par",40,60,14),("MAT005","Forro","unidade",25,40,10),("MAT006","Palmilha","par",35,55,8),("MAT007","Embalagem","caixa",100,150,3),("MAT008","Etiqueta","rolo",8,15,6)]
    for cod,nom,un,est,pt,lt in mat_d:
        cur.execute("INSERT INTO materiais(codigo,nome,unidade,estoque_atual,ponto_reposicao,lead_time_dias) VALUES (?,?,?,?,?,?)", (cod, nom, un, est, pt, lt))

    # BOM (12 registros)
    bom_d = [(1,1,0.5),(1,2,0.2),(1,4,1.0),(1,7,0.1),(2,2,1.5),(2,3,0.1),(2,6,0.3),(2,8,0.05),(3,1,1.2),(3,5,0.8),(3,3,0.15),(3,4,2.0)]
    for mid, maid, qp in bom_d:
        cur.execute("INSERT INTO bom(modelo_id, material_id, quantidade_por_par) VALUES (?,?,?)", (mid, maid, qp))

    conn.commit()
    print("=== Resumo ===")
    for t in ["etapas","maquinas","modelos","ordens_producao","ordens_etapas","apontamentos","paradas","materiais","bom"]:
        cur.execute(f"SELECT COUNT(*) FROM {t}")
        print(f"  {t}: {cur.fetchone()[0]}")
    print(f"\nBanco: {DB_PATH}")
    conn.close()

if __name__ == "__main__":
    main()