# Roteiro da demonstração

O enunciado pede uma demonstração "em consonância com a apresentação, destacando a API, funcionalidades e
aspectos arquiteturais", mais a integração com LLM (atividade extra). Este roteiro junta as partes A e B numa
ordem só. Os tempos são estimativas; ajuste ao tempo que o grupo tiver.

## Antes da apresentação (em casa, no computador que vai ser usado)

```bash
cd demo/parte-a
docker compose up -d
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp rag/.env.example rag/.env                           # colar a chave do Groq
python arquitetura/medir.py                            # ~2 min; gera resultados.md e planos.txt
python rag/carregar.py                                 # baixa o modelo (~120 MB) na 1ª vez
cd ../parte-b
python preparar.py                                     # tabelas da parte B
./rodar.sh                                             # gera saidas/01..04 (confere que tudo roda)
python atualizar.py                                    # gera saidas/05
```

Deixar abertos: um terminal com o `psql` (`docker compose -f demo/parte-a/docker-compose.yml exec db psql -U
sgbd -d vetorial`), um terminal Python com o venv ativo e os arquivos de `saidas/` como plano B, caso algo falhe
ao vivo. A internet só é necessária para o LLM (Groq).

## Ao vivo

| # | Bloco | O que rodar | O que apontar | Tempo |
|---|---|---|---|---|
| 1 | Instalação | no psql: `\dx` e `SELECT amname FROM pg_am;` | é uma extensão; HNSW e IVFFlat ao lado de btree e gin | 1 min |
| 2 | API | trechos de `sql/01_api.sql`: `CREATE TABLE` com `vector(3)`, `INSERT`, os operadores e o kNN; o erro de dimensão; `UPDATE ... RETURNING` | a API é SQL; tipos e restrições como no relacional | 3 min |
| 3 | Arquitetura (parte A) | mostrar `arquitetura/resultados.md` e um plano de `arquitetura/planos.txt` | o índice muda o resultado (recall); filtro depois do índice; WAL 3,7× | 3 min |
| 4 | Junções | `sql/02_juncoes.sql` seções 1 a 3 | `LATERAL` usa o HNSW; a junção por similaridade não tem hash/merge join | 2 min |
| 5 | Múltiplos vetores | `sql/03_multivetor.sql` seções A3 e C1/C2 | sem recurso pronto, mas é SQL; parágrafos acham os incisos certos | 2 min |
| 6 | Consulta híbrida | `sql/04_hibrida.sql` seções 1 (EXPLAIN), 2c (RRF) e 3 (2 de 5, depois 5 de 5) | `WHERE` comum; filtro depois do índice; busca iterativa | 3 min |
| 7 | Atualização | `python atualizar.py` | MVCC: a outra sessão vê o antigo; no `COMMIT`, a busca já muda; HOT x vetor alterado | 2 min |
| 8 | Atividade extra (LLM) | `python rag/perguntar.py "Quantas vezes posso trancar o curso?" --sem-contexto` e depois sem a flag; depois com `--capitulo "Capítulo IV"` | o LLM inventa sozinho e acerta com o contexto do pgvector; a recuperação é SQL | 3 min |

Total: ~19 min. Para encurtar, os blocos 3 e 5 podem virar só slides com a saída gravada.

## Dicas

- Copiar e colar no psql trechos do arquivo `.sql` (com os comentários) em vez de digitar.
- `\x` no psql alterna a exibição vertical, útil para linhas largas.
- Vetores de 384 dimensões ocupam a tela inteira: nunca dar `SELECT *` em `trechos`; usar `left(texto, 60)`.
- Se o banco tiver sido recriado, rodar de novo `rag/carregar.py` e depois `preparar.py` (nessa ordem).
- O `atualizar.py` devolve o Art. 73 ao texto original no fim, então pode ser rodado quantas vezes for preciso.
