"""Prepara as tabelas da parte B (API e funcionalidades) a partir do corpus do RGCG da parte A.

Uso (com o banco de demo/parte-a no ar):
    python preparar.py        # ~1 a 2 min num i3; o modelo de embeddings é baixado na primeira vez

Cria, ao lado da tabela trechos da parte A (um vetor por artigo):
- capitulos   tabela relacional comum (chave, título), referenciada por trechos: serve para as junções;
                também guarda o embedding do título, um segundo vetor por documento;
- paragrafos  cada artigo quebrado em parágrafos/incisos, um vetor por parágrafo: vários vetores por
                documento (multi-vector), ligados ao artigo por chave estrangeira;
- perguntas   perguntas de exemplo já com o embedding: assim os scripts SQL rodam no psql, sem Python,
                pegando o vetor da consulta com uma subconsulta;
- trechos.busca  coluna tsvector (busca textual do próprio PostgreSQL) para a consulta híbrida
                   texto + vetor.
"""
import json
import sys
import time
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector

RAG = Path(__file__).resolve().parent.parent / "parte-a" / "rag"
sys.path.insert(0, str(RAG))
from embeddings import DIMENSAO, Embedder  # noqa: E402

URL = "postgresql://sgbd:sgbd@127.0.0.1:5434/vetorial"
CORPUS = RAG / "rgcg_artigos.jsonl"

PERGUNTAS = {
    "trancamento": "Quantas vezes posso trancar o curso?",
    "nota": "Qual a nota mínima para ser aprovado?",
    "frequencia": "Qual a frequência mínima para não reprovar por falta?",
    "segunda_chamada": "Perdi uma prova, posso fazer segunda chamada?",
    "estagio": "Posso cancelar uma disciplina porque comecei um estágio?",
    "exclusao": "Em que casos o estudante é desligado do curso?",
    "colacao": "Como funciona a colação de grau?",
    "reprovacao": "Quantas vezes posso reprovar na mesma disciplina?",
    "gestante": "Gestante tem direito a tratamento excepcional?",
}


def main() -> None:
    artigos = [json.loads(linha) for linha in CORPUS.open(encoding="utf-8")]
    modelo = Embedder()

    with psycopg.connect(URL, autocommit=True) as c:
        c.execute("CREATE EXTENSION IF NOT EXISTS vector")
        register_vector(c)
        if not c.execute("SELECT to_regclass('trechos')").fetchone()[0]:
            raise SystemExit("Falta a tabela trechos: rode antes  python ../parte-a/rag/carregar.py")

        t0 = time.perf_counter()
        # ---- capitulos: tabela relacional comum, com um vetor do título
        capitulos = {}
        for a in artigos:
            capitulos.setdefault(a["capitulo"], (len(capitulos) + 1, a["titulo_capitulo"]))
        titulos = modelo.documentos([t for _, t in capitulos.values()])
        c.execute("ALTER TABLE trechos DROP CONSTRAINT IF EXISTS trechos_capitulo_fkey")
        c.execute("DROP TABLE IF EXISTS paragrafos, capitulos, perguntas")
        c.execute(f"""CREATE TABLE capitulos (
            capitulo text PRIMARY KEY,
            ordem int NOT NULL UNIQUE,
            titulo text NOT NULL,
            embedding_titulo vector({DIMENSAO}) NOT NULL)""")
        with c.cursor() as cur:
            cur.executemany("INSERT INTO capitulos VALUES (%s, %s, %s, %s)",
                            [(cap, ordem, titulo, v) for (cap, (ordem, titulo)), v in zip(capitulos.items(), titulos)])
        # integridade referencial entre a tabela com vetores e a tabela comum
        c.execute("ALTER TABLE trechos ADD CONSTRAINT trechos_capitulo_fkey "
                  "FOREIGN KEY (capitulo) REFERENCES capitulos (capitulo)")

        # ---- paragrafos: vários vetores por artigo
        paragrafos = [(a["id"], i, p.strip()) for a in artigos
                      for i, p in enumerate(x for x in a["texto"].split("\n") if x.strip())]
        vetores = modelo.documentos([p for _, _, p in paragrafos])
        c.execute(f"""CREATE TABLE paragrafos (
            id serial PRIMARY KEY,
            trecho_id text NOT NULL REFERENCES trechos (id) ON DELETE CASCADE,
            ordem int NOT NULL,
            texto text NOT NULL,
            embedding vector({DIMENSAO}) NOT NULL)""")
        with c.cursor().copy("COPY paragrafos (trecho_id, ordem, texto, embedding) FROM STDIN WITH (FORMAT BINARY)") as copia:
            copia.set_types(["text", "int4", "text", "vector"])
            for (tid, ordem, texto), v in zip(paragrafos, vetores):
                copia.write_row((tid, ordem, texto, v))
        c.execute("CREATE INDEX ON paragrafos USING hnsw (embedding vector_cosine_ops)")
        c.execute("CREATE INDEX ON paragrafos (trecho_id)")

        # ---- perguntas com o embedding pronto (prefixo "query:" do E5)
        c.execute(f"CREATE TABLE perguntas (id text PRIMARY KEY, texto text NOT NULL, embedding vector({DIMENSAO}) NOT NULL)")
        with c.cursor() as cur:
            cur.executemany("INSERT INTO perguntas VALUES (%s, %s, %s)",
                            [(k, t, modelo.pergunta(t)) for k, t in PERGUNTAS.items()])

        # ---- busca textual do PostgreSQL, para a consulta híbrida texto + vetor
        c.execute("ALTER TABLE trechos DROP COLUMN IF EXISTS busca")
        c.execute("ALTER TABLE trechos ADD COLUMN busca tsvector "
                  "GENERATED ALWAYS AS (to_tsvector('portuguese', texto)) STORED")
        c.execute("CREATE INDEX trechos_busca_idx ON trechos USING gin (busca)")
        c.execute("VACUUM ANALYZE trechos, capitulos, paragrafos, perguntas")

        print(f"embeddings e carga em {time.perf_counter() - t0:.1f} s")
        for t in ("capitulos", "trechos", "paragrafos", "perguntas"):
            n = c.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            print(f"  {t}: {n} linhas")


if __name__ == "__main__":
    main()
