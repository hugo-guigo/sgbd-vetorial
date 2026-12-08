"""Passo 1 e 2 do RAG: gera os embeddings dos 142 artigos do RGCG e guarda no pgvector.

Uso: python rag/carregar.py   (uns 30 s num i3; o modelo de ~120 MB é baixado na primeira vez)

A tabela guarda o vetor ao lado dos atributos comuns (capítulo, artigo, página, texto). É isso que permite
a consulta híbrida: filtro relacional (WHERE capitulo = ...) e ordenação por similaridade na mesma consulta.
"""
import json
import time
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector

from embeddings import DIMENSAO, Embedder

URL = "postgresql://sgbd:sgbd@127.0.0.1:5434/vetorial"
CORPUS = Path(__file__).parent / "rgcg_artigos.jsonl"


def main() -> None:
    artigos = [json.loads(linha) for linha in CORPUS.open(encoding="utf-8")]
    t0 = time.perf_counter()
    vetores = Embedder().documentos([a["texto"] for a in artigos])
    print(f"{len(artigos)} embeddings de {DIMENSAO} dimensões em {time.perf_counter() - t0:.1f} s")

    with psycopg.connect(URL, autocommit=True) as c:
        c.execute("CREATE EXTENSION IF NOT EXISTS vector")
        register_vector(c)
        # CASCADE: a parte B liga paragrafos a trechos por chave estrangeira (só a restrição é removida)
        c.execute("DROP TABLE IF EXISTS trechos CASCADE")
        c.execute(f"""CREATE TABLE trechos (
            id text PRIMARY KEY,
            capitulo text NOT NULL,
            titulo_capitulo text NOT NULL,
            artigo int,
            pagina int NOT NULL,
            texto text NOT NULL,
            embedding vector({DIMENSAO}) NOT NULL)""")
        with c.cursor().copy("COPY trechos (id, capitulo, titulo_capitulo, artigo, pagina, texto, embedding) "
                             "FROM STDIN WITH (FORMAT BINARY)") as copia:
            copia.set_types(["text", "text", "text", "int4", "int4", "text", "vector"])
            for a, v in zip(artigos, vetores):
                copia.write_row((a["id"], a["capitulo"], a["titulo_capitulo"], a["artigo"], a["pagina"], a["texto"], v))
        # Índice aproximado para a similaridade e B-tree para o filtro: os dois convivem na mesma tabela.
        c.execute("CREATE INDEX ON trechos USING hnsw (embedding vector_cosine_ops)")
        c.execute("CREATE INDEX ON trechos (capitulo)")
        c.execute("ANALYZE trechos")
        linhas = c.execute("SELECT count(*) FROM trechos").fetchone()[0]
        indices = [r[0] for r in c.execute("SELECT indexname FROM pg_indexes WHERE tablename = 'trechos'")]
        print(f"tabela trechos: {linhas} linhas, índices: {', '.join(indices)}")


if __name__ == "__main__":
    main()
