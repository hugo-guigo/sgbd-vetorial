# Demonstração da parte B: API e funcionalidades

Usa o mesmo banco e o mesmo venv da parte A (pgvector 0.8.7 no PostgreSQL 18.7, porta 5434) e o mesmo corpus
(RGCG da UFG). Tudo roda local e de graça; o LLM não é necessário aqui.

## Preparar (uma vez)

```bash
cd demo/parte-a && docker compose up -d && source .venv/bin/activate   # ver demo/parte-a/README.md
python rag/carregar.py           # tabela trechos (142 artigos, um vetor por artigo)
cd ../parte-b
python preparar.py               # capitulos, paragrafos (584 vetores), perguntas e a coluna de busca textual
```

## Rodar

```bash
./rodar.sh                       # todos os scripts SQL no psql do contêiner; saída em saidas/
./rodar.sh 03                    # só um
python atualizar.py              # atualização de vetores (precisa do modelo: fica em Python)
```

No Windows, sem bash: `docker compose -f ../parte-a/docker-compose.yml exec -T db psql -U sgbd -d vetorial -a
< sql/01_api.sql`.

| Arquivo | Seção da apresentação | Mostra |
|---|---|---|
| `sql/01_api.sql` | API | extensão e catálogo, tipos e literais, DDL, carga (`INSERT`, `COPY`, upsert), operadores e funções, `UPDATE`/`DELETE`, índices e parâmetros |
| `sql/02_juncoes.sql` | Funcionalidades: junções | junção com tabela relacional, kNN join com `LATERAL`, junção por similaridade (e por que não há hash join), centróides por capítulo, chave estrangeira |
| `sql/03_multivetor.sql` | Funcionalidades: múltiplos vetores | vários vetores na consulta (média, soma, RRF), vários por linha (artigo + título), vários por documento (parágrafos, MaxSim, estilo ColBERT) |
| `sql/04_hibrida.sql` | Funcionalidades: consulta híbrida | `WHERE` e o plano escolhido, texto (`tsvector`) + vetor com RRF, filtro depois do índice e busca iterativa, índice parcial |
| `atualizar.py` | Funcionalidades: atualização | emenda transacional (MVCC, visível no `COMMIT`), inserir/apagar, atomicidade, HOT x vetor alterado, WAL, crescimento do índice, `VACUUM`/`REINDEX` |

As saídas da última execução ficam em `saidas/` (plano B se algo falhar ao vivo). Explicações e perguntas
prováveis: `docs/api.md` e `docs/funcionalidades.md`. Roteiro completo: `docs/demonstracao.md`.

Observação: `preparar.py` liga `paragrafos` a `trechos` por chave estrangeira; por isso o `carregar.py` da parte
A apaga `trechos` com `CASCADE`. Depois de rodar `carregar.py` de novo, rode `preparar.py` de novo.
