# Demonstração da parte A: arquitetura e integração com LLM

Tudo roda local, de graça: PostgreSQL 18.7 com pgvector 0.8.7 em Docker, embeddings na CPU e o LLM no plano
gratuito do Groq.

## Subir o banco

```bash
cd demo/parte-a
docker compose up -d            # porta 5434 no computador
python -m venv .venv
.venv/Scripts/activate          # Windows (no Linux/Mac: source .venv/bin/activate)
pip install -r requirements.txt
```

## 1. Evidências de arquitetura (~40 s)

```bash
python arquitetura/medir.py     # ou --n 10000 para uma versão rápida
```

Gera `arquitetura/resultados.md` (armazenamento, índices, filtro depois do índice, WAL e MVCC) e
`arquitetura/planos.txt` (saídas do EXPLAIN). Os vetores são sintéticos, com semente fixa.

## 2. RAG com o RGCG (atividade extra)

```bash
cp rag/.env.example rag/.env    # e cole a sua chave do Groq (console.groq.com, grátis)
python rag/carregar.py          # 142 artigos do RGCG -> embeddings -> tabela trechos (~30 s)

python rag/perguntar.py "Quantas vezes posso trancar o curso?" --sem-contexto   # o LLM sozinho
python rag/perguntar.py "Quantas vezes posso trancar o curso?"                  # com o pgvector
python rag/perguntar.py "Qual a nota mínima para ser aprovado?" --capitulo "Capítulo IV"  # híbrida
```

`rag/planos.txt` mostra qual plano o PostgreSQL escolhe para essa busca.

Corpus: `rag/rgcg_artigos.jsonl`, extraído do RGCG da UFG (Resolução CEPEC nº 1791/2022,
https://sistemas.ufg.br/consultas_publicas/resolucoes/arquivos/Resolucao_CEPEC_2022_1791.pdf).

## Desligar

```bash
docker compose down             # mantém os dados; "down -v" apaga
```

Explicações e perguntas prováveis: `docs/historico.md`, `docs/arquitetura.md` e
`docs/atividade-extra-llm.md`.
