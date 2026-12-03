# Aspectos arquiteturais do pgvector, em contraste com o relacional (Pessoa A)

Fontes: README e código-fonte do pgvector 0.8.7 (`src/vector.h`, `src/hnsw.h`, `src/ivfflat.h`) e as
medições em `demo/parte-a/arquitetura/` (rodar `python arquitetura/medir.py`; os números variam um pouco
a cada rodada). Ambiente: pgvector 0.8.7 no PostgreSQL 18.7, em Docker, num PC com i3.

A ideia que amarra tudo: **o pgvector não tem motor próprio**. Ele pluga no PostgreSQL um tipo de dado,
operadores e dois métodos de acesso de índice. Então armazenamento, transações e planejador são os do
relacional visto em sala; o que muda é **o que um índice garante** e **como uma consulta é respondida**.

## 1. Motor de armazenamento

**Como o vetor é guardado.** `vector` é um tipo de tamanho variável (varlena), como `text`:

```c
typedef struct Vector {
    int32 vl_len_;   /* cabeçalho de tamanho do Postgres */
    int16 dim;       /* número de dimensões */
    int16 unused;
    float x[];       /* os elementos, float de 4 bytes */
} Vector;
```

Cada vetor ocupa `4 x dimensões + 8` bytes (medido: `vector(128)` = 520 bytes). Até 16.000 dimensões;
elementos finitos (sem NaN nem infinito). `halfvec` usa 2 bytes por elemento.

**Onde ele fica.** Na própria linha da tabela (heap), em páginas de 8 kB, junto dos outros atributos.
Quando a linha passa de ~2 kB, o Postgres move o valor para a tabela **TOAST** (armazenamento `EXTERNAL`
desde a 0.6.0: fora da linha, sem compressão, porque floats quase não comprimem). Medido: 200 vetores de
1536 dimensões (6.152 bytes cada) ocupam 16 kB na tabela e 1,6 MB no TOAST.

| | Relacional típico | Com vetores |
|---|---|---|
| Tamanho de um atributo | poucos bytes (int, data, varchar curto) | 0,5 a 6 kB por vetor |
| Linhas por página de 8 kB | dezenas a centenas | ~14 com vector(128) (medido: 28 MB para 50 mil linhas); com 1536 dims o vetor nem cabe bem na linha e vai para o TOAST |
| TOAST | exceção (textos longos) | caminho comum para embeddings grandes |

Consequência: varrer a tabela inteira é caro em I/O, e é por isso que os índices vetoriais importam.

## 2. Índices

**No relacional,** a B-tree responde igualdade e intervalo (`=`, `<`, `BETWEEN`) porque os valores têm
**ordem total**, e a resposta é **exata**: criar um índice muda o custo, nunca o resultado.

**Com vetores,** a pergunta é "quais os k mais próximos deste vetor?". Não existe ordem total útil em 384
dimensões, e a busca exata obriga a calcular a distância para todas as linhas. Por isso o pgvector oferece
índices de **vizinhos aproximados** (ANN): trocam um pouco de *recall* por velocidade. Criar o índice
**muda o resultado** da consulta.

Os dois são *index access methods* do Postgres, a mesma interface da B-tree, GiST e GIN
(`CREATE INDEX ... USING hnsw`), com uma *operator class* por distância (`vector_l2_ops`,
`vector_cosine_ops`, `vector_ip_ops`...). Os dados ficam em páginas do próprio Postgres:

- **IVFFlat** (desde a 0.1.0): roda k-means e divide os vetores em `lists` listas. A página de listas guarda
  o centróide de cada uma (`IvfflatListData`: centro e primeira página da lista). Na consulta, compara com
  os centróides e varre só as `probes` listas mais próximas. Precisa de dados antes de criar (tem treino).
- **HNSW** (desde a 0.5.0): grafo de vizinhança em camadas. A página 0 guarda o ponto de entrada; cada
  elemento é uma tupla com o vetor e até 10 ponteiros para a heap, mais uma tupla com os vizinhos.
  Parâmetros: `m` (vizinhos por camada, 16), `ef_construction` (64) e, na consulta, `hnsw.ef_search` (40).
  Não precisa de treino; constrói mais devagar e ocupa mais memória.

**Medido** (50 mil vetores sintéticos de 128 dimensões, 50 consultas de 10 vizinhos, distância L2):

| Estratégia | Criação | Tamanho | Recall@10 (aleatório) | Recall@10 (grupos) | Latência (grupos) |
|---|---|---|---|---|---|
| Exata (Seq Scan + ordenação) | - | heap 28 MB | 1,00 | 1,00 | 13,4 ms |
| HNSW, ef_search 40 | 5 a 14 s | 40 MB | 0,38 | 0,97 | 1,0 ms |
| HNSW, ef_search 100 | | | 0,57 | 0,98 | 1,2 ms |
| IVFFlat, 50 listas, 1 probe | ~1 s | 26 MB | 0,08 | 1,00 | 1,3 ms |
| IVFFlat, 50 listas, 7 probes | | | 0,36 | 1,00 | 6,3 ms |

Como ler: no conjunto **aleatório** (pior caso: em 128 dimensões as distâncias ficam parecidas e não há
vizinhança de verdade) os índices aproximados erram muito. No conjunto em **grupos** (100 centros, como
embeddings reais, que se agrupam por assunto) o HNSW acerta 97% com 1/13 do tempo. O índice vetorial é
maior que a própria tabela (40 MB contra 28 MB); a B-tree da chave primária tem 1,1 MB.

## 3. Processamento de consultas

O planejador é o mesmo, **baseado em custo**. O índice vetorial só entra numa forma de consulta:

```sql
SELECT ... FROM itens ORDER BY embedding <-> :q LIMIT 10;
```

O índice devolve as tuplas **em ordem de distância** (no plano: `Index Scan ... Order By:`), assim como a
B-tree devolve em ordem de chave para um `ORDER BY coluna LIMIT`. Sem índice, o plano é
`Seq Scan` + `Sort (top-N heapsort)`: a busca exata.

O planejador escolhe pelo custo, como sempre (planos em `demo/parte-a/rag/planos.txt`):

- tabela pequena (142 artigos do RAG): prefere ler tudo e ordenar, ou seja, busca exata, mesmo com HNSW;
- consulta híbrida com filtro seletivo (`WHERE capitulo = 'Capítulo IV'`): usa a **B-tree** do filtro e
  ordena só essas linhas por distância, de novo exata;
- só com `enable_seqscan = off` o mesmo SQL passa a usar o HNSW.

**Filtro depois do índice (o ponto mais interessante).** Num índice aproximado, o `WHERE` é aplicado
**depois** de o índice entregar seus candidatos. Com `ef_search = 40` e um filtro que pega ~10% das linhas,
sobram ~4. Medido: a consulta pediu 10 linhas com `categoria = 3` e recebeu 6 (aleatório) e 2 (grupos).
Num relacional isso nunca acontece: o `LIMIT 10` com filtro devolve 10 se houver 10. Saídas:

- **busca iterativa** (0.8.0+): `SET hnsw.iterative_scan = strict_order` faz o índice continuar varrendo até
  completar o `LIMIT` (medido: 10 de 10);
- índice B-tree no atributo do filtro (exato quando o filtro é seletivo, como no RAG);
- índice parcial (`... USING hnsw ... WHERE categoria = 3`) ou particionamento por categoria.

## 4. Processamento de transações

Os vetores herdam as garantias do PostgreSQL:

- **MVCC:** medido. Uma transação fez `UPDATE` num vetor sem confirmar; outra sessão continuou vendo o vetor
  antigo. Depois do `ROLLBACK`, o vetor voltou ao original. Leituras não bloqueiam escritas, como em sala.
- **WAL e recuperação:** os índices gravam no WAL (por *Generic WAL Records*), então valem recuperação após
  queda, replicação e recuperação para um ponto no tempo. Custo medido: 1.000 `INSERT`s geraram 2,4 MB de
  WAL com o índice HNSW e 0,65 MB sem ele (3,7 vezes mais), porque cada inserção liga o vetor novo a
  vizinhos e altera páginas deles.
- **Atomicidade com o resto dos dados:** o vetor e os atributos comuns mudam na mesma transação; não há
  dois sistemas para manter sincronizados.
- **Remoção e VACUUM:** `DELETE` deixa tuplas mortas, que também atrapalham o índice aproximado (podem
  reduzir o número de resultados). O VACUUM do HNSW precisa reparar o grafo e é lento; a documentação
  sugere `REINDEX INDEX CONCURRENTLY` antes do `VACUUM`.

Contraste: vários SGBDs vetoriais especializados nasceram para busca e oferecem garantias de transação
mais fracas que o ACID entre várias linhas (conferir caso a caso). No pgvector, a resposta para
"e as transações?" é "as mesmas do Postgres".

## Resumo para um slide

| Aspecto | Relacional (PostgreSQL) | Com pgvector |
|---|---|---|
| Armazenamento | heap, páginas de 8 kB, TOAST para valores grandes | o mesmo; vetor é varlena de 4d+8 bytes e cai no TOAST com frequência |
| Índice | B-tree exata, ordem total, igualdade e intervalo | HNSW e IVFFlat aproximados, ordem por distância; o índice muda o resultado |
| Consulta | planejador por custo; filtro antes do LIMIT | o mesmo planejador; com índice aproximado o filtro vem depois (busca iterativa resolve) |
| Transação | MVCC, WAL, ACID | as mesmas; índice vetorial gera mais WAL por inserção |

## Perguntas que podem cair

- **Por que o resultado muda quando eu crio o índice?** Porque HNSW e IVFFlat são aproximados: exploram
  só parte do grafo ou das listas. Sem índice o Postgres calcula a distância para todas as linhas (exato).
- **HNSW ou IVFFlat?** HNSW tem melhor recall pela mesma latência e não precisa de dados para ser criado;
  IVFFlat constrói mais rápido e ocupa menos (medido: ~1 s e 26 MB contra 5 a 14 s e 40 MB).
- **Por que o índice não foi usado?** A consulta precisa de `ORDER BY <operador de distância> LIMIT`, em
  ordem crescente; e em tabela pequena o planejador prefere a varredura, que custa menos.
- **Como fica a consulta híbrida?** Filtro em SQL normal (`WHERE`). Com índice aproximado o filtro é
  aplicado depois; usar busca iterativa, B-tree no filtro, índice parcial ou partição.
- **Tem transação?** Sim, MVCC e WAL do Postgres. Medimos o isolamento e o custo de WAL do índice.
- **O que é recall@10?** A fração dos 10 vizinhos exatos que a busca aproximada devolveu.
