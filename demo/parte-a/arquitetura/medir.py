"""Evidências dos aspectos arquiteturais do pgvector, sempre contra o que o relacional faz.

Uso (com o banco do docker-compose no ar):
    python arquitetura/medir.py            # 50 mil vetores, uns 2 minutos num i3
    python arquitetura/medir.py --n 10000  # versão rápida

Gera arquitetura/resultados.md (tabelas) e arquitetura/planos.txt (saídas do EXPLAIN).
Dois conjuntos sintéticos, com semente fixa:
- "aleatório": vetores uniformes. É o pior caso para índice aproximado: em 128 dimensões as distâncias
  ficam parecidas e não há vizinhança de verdade.
- "grupos": 100 centros e cada vetor perto de um deles, como embeddings reais, que formam grupos por assunto.
Nenhum dos dois é um conjunto real; os números servem para mostrar o mecanismo, não para comparar produtos.
"""
import argparse
import statistics
import time
from pathlib import Path

import numpy as np
import psycopg
from pgvector.psycopg import register_vector

URL = "postgresql://sgbd:sgbd@127.0.0.1:5434/vetorial"
PASTA = Path(__file__).parent
DIM = 128
K = 10
CONSULTAS = 50
CATEGORIAS = 10  # a coluna categoria divide a tabela em 10 partes de ~10%


def conectar() -> psycopg.Connection:
    conexao = psycopg.connect(URL, autocommit=True)
    conexao.execute("CREATE EXTENSION IF NOT EXISTS vector")
    register_vector(conexao)
    return conexao


GRUPOS = 100


def gerar(tipo: str, n: int, rng: np.random.Generator, centros: np.ndarray) -> np.ndarray:
    if tipo == "aleatório":
        return rng.random((n, DIM), dtype=np.float32)
    escolhidos = centros[rng.integers(0, GRUPOS, n)]
    return (escolhidos + rng.normal(0, 0.1, (n, DIM))).astype(np.float32)


def carregar(c: psycopg.Connection, vetores: np.ndarray) -> float:
    c.execute("DROP TABLE IF EXISTS itens")
    c.execute(f"CREATE TABLE itens (id bigint PRIMARY KEY, categoria int NOT NULL, embedding vector({DIM}) NOT NULL)")
    t0 = time.perf_counter()
    with c.cursor().copy("COPY itens (id, categoria, embedding) FROM STDIN WITH (FORMAT BINARY)") as copia:
        copia.set_types(["int8", "int4", "vector"])
        for i, v in enumerate(vetores):
            copia.write_row((i, i % CATEGORIAS, v))
    segundos = time.perf_counter() - t0
    c.execute("VACUUM ANALYZE itens")
    return segundos


def tamanho(c, relacao: str) -> str:
    return c.execute("SELECT pg_size_pretty(pg_relation_size(%s))", (relacao,)).fetchone()[0]


def buscar(c, q, filtro: str = "") -> tuple[list[int], float]:
    t0 = time.perf_counter()
    linhas = c.execute(f"SELECT id FROM itens {filtro} ORDER BY embedding <-> %s LIMIT {K}", (q,)).fetchall()
    return [x[0] for x in linhas], 1000 * (time.perf_counter() - t0)


def rodada(c, consultas, verdade, ajustes: list[str]) -> tuple[float, float]:
    """(recall@K médio, mediana da latência em ms) com os SETs dados."""
    for s in ajustes:
        c.execute(s)
    recalls, tempos = [], []
    for q, certo in zip(consultas, verdade):
        achados, ms = buscar(c, q)
        recalls.append(len(set(achados) & set(certo)) / K)
        tempos.append(ms)
    return statistics.mean(recalls), statistics.median(tempos)


def plano(c, sql: str, params=()) -> str:
    return "\n".join(x[0] for x in c.execute("EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF) " + sql, params))


def wal_de(c, sql: str) -> int:
    antes = c.execute("SELECT pg_current_wal_insert_lsn()").fetchone()[0]
    c.execute(sql)
    return c.execute("SELECT pg_wal_lsn_diff(pg_current_wal_insert_lsn(), %s)::bigint", (antes,)).fetchone()[0]


def indices(c, n: int, rng, centros, tipo: str, planos: list[str]) -> list[str]:
    """Seção 2 para um conjunto: busca exata contra HNSW e IVFFlat, e o filtro depois do índice."""
    # ---- 2. busca exata (sem índice vetorial) e verdade para o recall
    consultas = gerar(tipo, CONSULTAS, rng, centros)
    verdade = [buscar(c, q)[0] for q in consultas]
    _, ms_exata = rodada(c, consultas, verdade, [])
    planos += [f"== [{tipo}] Busca exata, sem índice vetorial", plano(c, f"SELECT id FROM itens ORDER BY embedding <-> %s LIMIT {K}",
                                                          (consultas[0],))]

    # ---- 3. índices
    c.execute("SET maintenance_work_mem = '256MB'")
    t0 = time.perf_counter()
    c.execute("CREATE INDEX itens_hnsw ON itens USING hnsw (embedding vector_l2_ops) WITH (m = 16, ef_construction = 64)")
    hnsw_s = time.perf_counter() - t0
    linhas = [("Exata (Seq Scan + ordenação)", "-", "-", 1.0, ms_exata)]
    for ef in (40, 100):
        r, ms = rodada(c, consultas, verdade, [f"SET hnsw.ef_search = {ef}"])
        linhas.append((f"HNSW, ef_search = {ef}", f"{hnsw_s:.1f} s", tamanho(c, "itens_hnsw"), r, ms))
    planos += [f"== [{tipo}] Com índice HNSW", plano(c, f"SELECT id FROM itens ORDER BY embedding <-> %s LIMIT {K}",
                                          (consultas[0],))]

    # Filtro em atributo comum: com índice aproximado, o filtro vem DEPOIS da varredura do índice.
    c.execute("SET hnsw.ef_search = 40")
    filtrada = f"SELECT id FROM itens WHERE categoria = 3 ORDER BY embedding <-> %s LIMIT {K}"
    poucos = len(c.execute(filtrada, (consultas[0],)).fetchall())
    planos += [f"== [{tipo}] HNSW com filtro (categoria = 3, ~10% das linhas), ef_search = 40", plano(c, filtrada, (consultas[0],))]
    c.execute("SET hnsw.iterative_scan = strict_order")
    iterativa = len(c.execute(filtrada, (consultas[0],)).fetchall())
    planos += [f"== [{tipo}] HNSW com filtro e busca iterativa (strict_order)", plano(c, filtrada, (consultas[0],))]
    c.execute("SET hnsw.iterative_scan = off")
    c.execute("DROP INDEX itens_hnsw")

    listas = max(n // 1000, 1)
    t0 = time.perf_counter()
    c.execute(f"CREATE INDEX itens_ivf ON itens USING ivfflat (embedding vector_l2_ops) WITH (lists = {listas})")
    ivf_s = time.perf_counter() - t0
    for probes in (1, round(listas ** 0.5)):
        r, ms = rodada(c, consultas, verdade, [f"SET ivfflat.probes = {probes}"])
        linhas.append((f"IVFFlat, lists = {listas}, probes = {probes}", f"{ivf_s:.1f} s", tamanho(c, "itens_ivf"), r, ms))
    planos += [f"== [{tipo}] Com índice IVFFlat", plano(c, f"SELECT id FROM itens ORDER BY embedding <-> %s LIMIT {K}",
                                             (consultas[0],))]
    c.execute("DROP INDEX itens_ivf")

    md = [f"## 2. Índices e processamento de consultas: conjunto {tipo}", "",
           f"{CONSULTAS} consultas de {K} vizinhos mais próximos (distância L2). Recall@{K}: fração dos {K} vizinhos "
           "exatos que o índice devolveu. Latência: mediana por consulta, ida e volta local.", "",
           "| Estratégia | Criação | Tamanho | Recall@10 | Latência |", "|---|---|---|---|---|"]
    md += [f"| {e} | {cr} | {tm} | {r:.2f} | {ms:.1f} ms |" for e, cr, tm, r, ms in linhas]
    md += ["", f"Filtro `categoria = 3` (~10% das linhas) com HNSW e `ef_search = 40`: a consulta pediu {K} e "
           f"recebeu {poucos} linhas, porque o filtro é aplicado depois da varredura do índice. Com "
           f"`hnsw.iterative_scan = strict_order` (pgvector 0.8.0+), recebeu {iterativa}.", ""]

    return md


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=50_000)
    n = parser.parse_args().n
    rng = np.random.default_rng(42)
    c = conectar()
    md, planos = [f"# Evidências de arquitetura do pgvector ({n} vetores sintéticos de {DIM} dimensões)", ""], []
    versao = c.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone()[0]
    pg = c.execute("SHOW server_version").fetchone()[0]
    md += [f"pgvector {versao} no PostgreSQL {pg}, em Docker, num PC com i3. Gerado por arquitetura/medir.py.", ""]

    # ---- 1. armazenamento
    centros = rng.random((GRUPOS, DIM), dtype=np.float32)
    carga = carregar(c, gerar("aleatório", n, rng, centros))
    md += ["## 1. Armazenamento", "",
           "| Medida | Valor |", "|---|---|",
           f"| Carga com COPY binário | {carga:.1f} s |",
           f"| Bytes de um vector({DIM}) (pg_column_size) | "
           f"{c.execute('SELECT pg_column_size(embedding) FROM itens LIMIT 1').fetchone()[0]} (4 x {DIM} + 8) |",
           f"| Tabela (heap) | {tamanho(c, 'itens')} |",
           f"| Índice B-tree da chave primária | {tamanho(c, 'itens_pkey')} |"]
    # Vetor grande vai para o TOAST, como um texto longo: a linha fica com um ponteiro.
    c.execute("DROP TABLE IF EXISTS grandes")
    c.execute("CREATE TABLE grandes (id int, embedding vector(1536))")
    c.execute("INSERT INTO grandes SELECT i, (SELECT array_agg(random())::vector(1536) FROM generate_series(1, 1536) "
              "WHERE i > 0) FROM generate_series(1, 200) i")
    toast = c.execute("SELECT reltoastrelid::regclass::text FROM pg_class WHERE relname = 'grandes'").fetchone()[0]
    md += [f"| 200 vetores de 1536 dimensões (6152 bytes cada): heap / TOAST | "
           f"{tamanho(c, 'grandes')} / {tamanho(c, toast)} |", ""]

    for tipo in ("aleatório", "grupos"):
        if tipo == "grupos":
            carregar(c, gerar("grupos", n, rng, centros))
        md += indices(c, n, rng, centros, tipo, planos)

    # ---- 4. transações e WAL
    c.execute("CREATE INDEX itens_hnsw ON itens USING hnsw (embedding vector_l2_ops)")
    novos = f"SELECT g, g % {CATEGORIAS}, (SELECT array_agg(random())::vector({DIM}) FROM generate_series(1, {DIM}) WHERE g > 0) " \
            f"FROM generate_series({n}, {n + 999}) g"
    wal_com = wal_de(c, f"INSERT INTO itens {novos}")
    c.execute(f"DELETE FROM itens WHERE id >= {n}")
    c.execute("DROP INDEX itens_hnsw")
    wal_sem = wal_de(c, f"INSERT INTO itens {novos}")
    c.execute(f"DELETE FROM itens WHERE id >= {n}")

    # MVCC: uma transação muda um vetor; outra sessão continua vendo o valor antigo até o COMMIT.
    outra = conectar()
    original = c.execute("SELECT embedding FROM itens WHERE id = 0").fetchone()[0]
    c.execute("BEGIN")
    c.execute(f"UPDATE itens SET embedding = array_fill(0, ARRAY[{DIM}])::vector WHERE id = 0")
    visto_fora = outra.execute("SELECT embedding = %s FROM itens WHERE id = 0", (original,)).fetchone()[0]
    c.execute("ROLLBACK")
    depois = c.execute("SELECT embedding = %s FROM itens WHERE id = 0", (original,)).fetchone()[0]
    md += ["## 3. Transações e durabilidade", "",
           "| Medida | Valor |", "|---|---|",
           f"| WAL gerado por 1000 INSERTs com índice HNSW | {wal_com / 1024:.0f} kB |",
           f"| WAL gerado pelos mesmos 1000 INSERTs sem índice vetorial | {wal_sem / 1024:.0f} kB |",
           f"| Outra sessão viu o vetor antigo durante o UPDATE não confirmado (MVCC) | {'sim' if visto_fora else 'não'} |",
           f"| Depois do ROLLBACK, o vetor voltou ao original | {'sim' if depois else 'não'} |", ""]

    (PASTA / "resultados.md").write_text("\n".join(md), encoding="utf-8")
    (PASTA / "planos.txt").write_text("\n\n".join(planos) + "\n", encoding="utf-8")
    c.execute("DROP TABLE IF EXISTS grandes")
    print("\n".join(md))


if __name__ == "__main__":
    main()
