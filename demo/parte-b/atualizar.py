"""05. Atualização de vetores: o vetor muda junto com o texto, na mesma transação, e o índice acompanha.

Uso (depois de preparar.py):
    python atualizar.py                 # ~30 s; imprime tudo e grava em saidas/05_atualizacao.txt

Por que em Python e não em SQL: quando o texto muda, o embedding tem que ser recalculado pelo modelo, e o
modelo roda na aplicação. O SGBD garante que texto, vetor e parágrafos mudem juntos (ou nada mude).
No fim o script devolve o Art. 73 ao texto original, para as outras demonstrações continuarem iguais.

Seções:
  1. emenda de um artigo: UPDATE do texto + vetor + parágrafos numa transação; outra sessão (MVCC) vê o antigo
     até o COMMIT e o novo logo depois, sem esperar "refresh" do índice;
  2. inserir e apagar um documento: aparece na busca no mesmo instante e some com o DELETE (CASCADE);
  3. atomicidade: um erro no meio da transação desfaz também a troca do vetor;
  4. custo físico: UPDATE que muda o vetor x UPDATE que não muda (HOT), WAL, crescimento do índice e VACUUM.
"""
import json
import sys
import time
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector

PASTA = Path(__file__).resolve().parent
RAG = PASTA.parent / "parte-a" / "rag"
sys.path.insert(0, str(RAG))
from embeddings import Embedder  # noqa: E402

URL = "postgresql://sgbd:sgbd@127.0.0.1:5434/vetorial"
CORPUS = RAG / "rgcg_artigos.jsonl"

# Textos FICTÍCIOS, só para a demonstração (o aviso fica fora do texto para não mudar o embedding).
EMENDA_73 = ("Art. 73. O trancamento de matrícula não poderá ocorrer por mais de 2 (dois) semestres letivos, "
             "consecutivos ou alternados.")
NOVO_ARTIGO = ("Art. 133. Ao estudante atleta que representar a UFG em competições oficiais será permitido o "
               "trancamento especial de até 1 (um) semestre, que não conta no limite do Art. 73.")

saida: list[str] = []


def p(texto: str = "") -> None:
    print(texto)
    saida.append(texto)


def conectar(autocommit: bool = True) -> psycopg.Connection:
    c = psycopg.connect(URL, autocommit=autocommit)
    register_vector(c)
    return c


def top(c, q, k: int = 3) -> list[tuple]:
    return c.execute("SELECT artigo, round((embedding <=> %(q)s)::numeric, 3), left(texto, 75) FROM trechos "
                     "ORDER BY embedding <=> %(q)s LIMIT %(k)s", {"q": q, "k": k}).fetchall()


def mostrar(titulo: str, linhas: list[tuple]) -> None:
    p(f"   {titulo}")
    for artigo, d, inicio in linhas:
        p(f"     Art. {artigo}  distância {d}  {inicio}...")


def trocar_artigo(c, modelo: Embedder, trecho_id: str, texto: str) -> None:
    """Texto, vetor do artigo e vetores dos parágrafos, tudo na transação corrente de c."""
    c.execute("UPDATE trechos SET texto = %s, embedding = %s WHERE id = %s",
              (texto, modelo.documentos([texto])[0], trecho_id))
    paragrafos = [x.strip() for x in texto.split("\n") if x.strip()]
    c.execute("DELETE FROM paragrafos WHERE trecho_id = %s", (trecho_id,))
    with c.cursor() as cur:
        cur.executemany("INSERT INTO paragrafos (trecho_id, ordem, texto, embedding) VALUES (%s, %s, %s, %s)",
                        [(trecho_id, i, t, v) for i, (t, v) in enumerate(zip(paragrafos, modelo.documentos(paragrafos)))])


def wal(c) -> str:
    return c.execute("SELECT pg_current_wal_insert_lsn()").fetchone()[0]


def wal_desde(c, lsn) -> int:
    return c.execute("SELECT pg_wal_lsn_diff(pg_current_wal_insert_lsn(), %s)::bigint", (lsn,)).fetchone()[0]


def main() -> None:
    original_73 = next(a["texto"] for a in map(json.loads, CORPUS.open(encoding="utf-8")) if a["id"] == "rgcg-art073")
    modelo = Embedder()
    q_tranc = modelo.pergunta("Quantas vezes posso trancar o curso?")
    q_atleta = modelo.pergunta("Sou atleta e vou competir pela UFG, posso trancar?")
    a, b = conectar(autocommit=False), conectar()  # a: quem escreve; b: outra sessão, só lê

    try:
        # ---------------------------------------------------------------- 1
        p("== 1. Emenda (fictícia) do Art. 73: texto, vetor e parágrafos mudam numa transação só")
        mostrar("antes (sessão B):", top(b, q_tranc))
        t0 = time.perf_counter()
        trocar_artigo(a, modelo, "rgcg-art073", EMENDA_73)
        ms = 1000 * (time.perf_counter() - t0)
        p(f"   sessão A: UPDATE trechos + DELETE/INSERT paragrafos feitos, SEM COMMIT ({ms:.0f} ms, inclui o modelo)")
        visto = b.execute("SELECT left(texto, 75) FROM trechos WHERE id = 'rgcg-art073'").fetchone()[0]
        n_par = b.execute("SELECT count(*) FROM paragrafos WHERE trecho_id = 'rgcg-art073'").fetchone()[0]
        p(f"   sessão B durante a transação (MVCC): \"{visto}...\" ({n_par} parágrafos, os antigos)")
        a.commit()
        mostrar("sessão B logo depois do COMMIT (sem esperar reconstrução nem refresh do índice):", top(b, q_tranc))
        n_par = b.execute("SELECT count(*) FROM paragrafos WHERE trecho_id = 'rgcg-art073'").fetchone()[0]
        visto = b.execute("SELECT left(texto, 75) FROM trechos WHERE id = 'rgcg-art073'").fetchone()[0]
        p(f"   sessão B lê agora: \"{visto}...\" ({n_par} parágrafo(s), os novos)")
        p()

        # ---------------------------------------------------------------- 2
        p("== 2. Inserir e apagar um documento (Art. 133 fictício)")
        mostrar("pergunta do atleta, antes:", top(b, q_atleta, 2))
        v = modelo.documentos([NOVO_ARTIGO])[0]
        a.execute("INSERT INTO trechos (id, capitulo, titulo_capitulo, artigo, pagina, texto, embedding) "
                  "VALUES ('demo-art133', 'Título III', 'DAS DISPOSIÇÕES FINAIS', 133, 99, %s, %s)", (NOVO_ARTIGO, v))
        a.execute("INSERT INTO paragrafos (trecho_id, ordem, texto, embedding) VALUES ('demo-art133', 0, %s, %s)",
                  (NOVO_ARTIGO, v))
        a.commit()
        mostrar("depois do INSERT + COMMIT:", top(b, q_atleta, 2))
        a.execute("DELETE FROM trechos WHERE id = 'demo-art133'")
        a.commit()
        sobrou = b.execute("SELECT count(*) FROM paragrafos WHERE trecho_id = 'demo-art133'").fetchone()[0]
        mostrar("depois do DELETE + COMMIT:", top(b, q_atleta, 2))
        p(f"   parágrafos do artigo apagado que sobraram: {sobrou} (ON DELETE CASCADE)")
        p()

        # ---------------------------------------------------------------- 3
        p("== 3. Atomicidade: erro no meio da transação desfaz a troca do vetor")
        antes = b.execute("SELECT embedding FROM trechos WHERE id = 'rgcg-art073'").fetchone()[0]
        a.execute("UPDATE trechos SET embedding = %s WHERE id = 'rgcg-art073'", (q_atleta,))
        p("   sessão A: UPDATE do vetor do Art. 73 feito; agora um INSERT que viola a chave estrangeira...")
        try:
            a.execute("INSERT INTO trechos (id, capitulo, titulo_capitulo, artigo, pagina, texto, embedding) "
                      "VALUES ('x', 'Capítulo XCIX', '?', 0, 0, 'x', %s)", (q_atleta,))
            a.commit()
        except psycopg.errors.ForeignKeyViolation as e:
            a.rollback()
            p(f"   ERRO: {str(e).splitlines()[0]}  -> ROLLBACK")
        depois = b.execute("SELECT embedding FROM trechos WHERE id = 'rgcg-art073'").fetchone()[0]
        p(f"   o vetor do Art. 73 continua o de antes: {'sim' if (antes == depois).all() else 'não'}")
        p()

        # ---------------------------------------------------------------- 4
        b.execute("DROP TABLE IF EXISTS par_copia")
        # fillfactor 50: cada linha tem ~1,7 kB (vetor de 1544 bytes + texto); sobra espaço na página para o HOT
        b.execute("CREATE TABLE par_copia WITH (fillfactor = 50) AS SELECT * FROM paragrafos")
        n = b.execute("SELECT count(*) FROM par_copia").fetchone()[0]
        p(f"== 4. Custo físico de atualizar vetores (cópia da tabela paragrafos, {n} linhas, índice HNSW)")
        b.execute("ALTER TABLE par_copia ADD PRIMARY KEY (id)")
        b.execute("CREATE INDEX par_copia_hnsw ON par_copia USING hnsw (embedding vector_cosine_ops)")
        b.execute("VACUUM ANALYZE par_copia")
        tam = lambda: b.execute("SELECT pg_relation_size('par_copia_hnsw')").fetchone()[0] / 1024  # noqa: E731
        stats = lambda: b.execute("SELECT n_tup_upd, n_tup_hot_upd, n_dead_tup FROM pg_stat_user_tables "  # noqa: E731
                                  "WHERE relname = 'par_copia'").fetchone()
        p(f"   índice HNSW recém-criado: {tam():.0f} kB")
        p(f"   | UPDATE de todas as {n} linhas | tempo | WAL | HOT | índice HNSW depois |")
        p("   |---|---|---|---|---|")

        def medir(rotulo: str, sql: str) -> None:
            upd0, hot0, _ = stats()
            lsn = wal(b)
            t = time.perf_counter()
            b.execute(sql)
            ms = 1000 * (time.perf_counter() - t)
            gerado = wal_desde(b, lsn)
            b.execute("SELECT pg_stat_force_next_flush()")
            time.sleep(0.6)
            upd, hot, _ = stats()
            p(f"   | {rotulo} | {ms:.0f} ms | {gerado / 1024:.0f} kB | {hot - hot0} de {upd - upd0} | {tam():.0f} kB |")

        medir("só a coluna ordem (sem índice)", "UPDATE par_copia SET ordem = ordem + 1")
        b.execute("VACUUM par_copia")
        medir("vetor com o mesmo valor", "UPDATE par_copia SET embedding = embedding")
        b.execute("VACUUM par_copia")
        for i in range(1, 4):
            medir(f"vetor alterado ({i}ª vez)",
                  "UPDATE par_copia SET embedding = l2_normalize(embedding + array_fill(0.001::real, ARRAY[384])::vector)")
        mortas = stats()[2]
        t = time.perf_counter()
        b.execute("VACUUM par_copia")
        p(f"   tuplas mortas antes do VACUUM: {mortas}; VACUUM: {1000 * (time.perf_counter() - t):.0f} ms; "
          f"índice depois do VACUUM: {tam():.0f} kB (o espaço é reaproveitado, não devolvido)")
        b.execute("REINDEX INDEX par_copia_hnsw")
        p(f"   depois do REINDEX: {tam():.0f} kB")
        b.execute("DROP TABLE par_copia")
    finally:
        a.rollback()
        trocar_artigo(a, modelo, "rgcg-art073", original_73)
        a.execute("DELETE FROM trechos WHERE id IN ('demo-art133', 'x')")
        a.commit()
        p()
        p("(Art. 73 devolvido ao texto original.)")
        (PASTA / "saidas").mkdir(exist_ok=True)
        (PASTA / "saidas" / "05_atualizacao.txt").write_text("\n".join(saida) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
