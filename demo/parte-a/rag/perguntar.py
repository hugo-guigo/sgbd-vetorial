"""Passos 3 e 4 do RAG: busca por similaridade no pgvector e manda o contexto para um LLM.

Uso:
    python rag/perguntar.py "Quantas vezes posso trancar o curso?"
    python rag/perguntar.py "Quantas vezes posso trancar o curso?" --sem-contexto   # o LLM sozinho, para comparar
    python rag/perguntar.py "Qual a nota mínima para aprovação?" --capitulo "Capítulo IV"   # consulta híbrida

LLM: openai/gpt-oss-20b no Groq, plano gratuito. A chave vai em GROQ_API_KEY (no ambiente ou num .env
nesta pasta, que o git ignora). Cada um do grupo usa a própria chave, criada em console.groq.com.
"""
import argparse
import os
import time
from pathlib import Path

import httpx
import psycopg
from dotenv import load_dotenv
from pgvector.psycopg import register_vector

from embeddings import Embedder

URL = "postgresql://sgbd:sgbd@127.0.0.1:5434/vetorial"
GROQ = "https://api.groq.com/openai/v1/chat/completions"
MODELO = "openai/gpt-oss-20b"
K = 4

# O mesmo SQL que vai no slide: similaridade (operador <=>, distância de cosseno) e, se pedido, o filtro
# num atributo comum. O ORDER BY ... LIMIT com o operador de distância é o que deixa o planejador usar o HNSW.
BUSCA = """SELECT capitulo, artigo, pagina, texto, embedding <=> %(q)s AS distancia
FROM trechos {filtro}
ORDER BY embedding <=> %(q)s
LIMIT %(k)s"""

SISTEMA = ("Você responde dúvidas sobre o Regulamento Geral dos Cursos de Graduação (RGCG) da UFG. Use somente "
           "os trechos fornecidos. Cite o artigo (ex.: Art. 73). Se os trechos não respondem, diga isso. "
           "Responda em português, em no máximo 3 frases.")


def buscar(c, q, k: int, capitulo: str | None) -> tuple[list[tuple], float]:
    filtro = "WHERE capitulo = %(capitulo)s" if capitulo else ""
    t0 = time.perf_counter()
    linhas = c.execute(BUSCA.format(filtro=filtro), {"q": q, "k": k, "capitulo": capitulo}).fetchall()
    return linhas, 1000 * (time.perf_counter() - t0)


def llm(mensagens: list[dict]) -> tuple[str, float]:
    chave = os.environ.get("GROQ_API_KEY")
    if not chave:
        raise SystemExit("Falta GROQ_API_KEY: crie uma chave grátis em console.groq.com e ponha no .env desta pasta.")
    t0 = time.perf_counter()
    r = httpx.post(GROQ, headers={"Authorization": f"Bearer {chave}"}, timeout=60,
                   json={"model": MODELO, "messages": mensagens, "temperature": 0, "reasoning_effort": "low"})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip(), 1000 * (time.perf_counter() - t0)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pergunta")
    parser.add_argument("--capitulo", help='filtro num atributo comum, ex.: "Capítulo IV"')
    parser.add_argument("--sem-contexto", action="store_true", help="pergunta ao LLM sem buscar no pgvector")
    args = parser.parse_args()
    load_dotenv(Path(__file__).parent / ".env")

    if args.sem_contexto:
        resposta, ms = llm([{"role": "system", "content": "Responda em português, em no máximo 3 frases."},
                            {"role": "user", "content": f"No regulamento da graduação da UFG: {args.pergunta}"}])
        print(f"\nLLM sem contexto ({ms:.0f} ms):\n{resposta}")
        return

    t0 = time.perf_counter()
    q = Embedder().pergunta(args.pergunta)
    ms_emb = 1000 * (time.perf_counter() - t0)
    with psycopg.connect(URL) as c:
        register_vector(c)
        trechos, ms_busca = buscar(c, q, K, args.capitulo)
    print(f"\n1. Embedding da pergunta: {ms_emb:.0f} ms (inclui carregar o modelo)")
    print(f"2. Busca no pgvector{' com filtro ' + args.capitulo if args.capitulo else ''}: {ms_busca:.1f} ms")
    for capitulo, artigo, pagina, texto, distancia in trechos:
        print(f"   Art. {artigo} ({capitulo}, p. {pagina}), distância {distancia:.3f}: {texto[:90]}...")
    contexto = "\n\n".join(f"[Art. {a}, p. {p}]\n{t}" for _, a, p, t, _ in trechos)
    resposta, ms_llm = llm([{"role": "system", "content": SISTEMA},
                            {"role": "user", "content": f"Trechos:\n{contexto}\n\nPergunta: {args.pergunta}"}])
    print(f"3. LLM ({MODELO}, {ms_llm:.0f} ms):\n{resposta}")


if __name__ == "__main__":
    main()
