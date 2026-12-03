# Evidências de arquitetura do pgvector (50000 vetores sintéticos de 128 dimensões)

pgvector 0.8.7 no PostgreSQL 18.7 (Debian 18.7-1.pgdg12+2), em Docker, num PC com i3. Gerado por arquitetura/medir.py.

## 1. Armazenamento

| Medida | Valor |
|---|---|
| Carga com COPY binário | 1.9 s |
| Bytes de um vector(128) (pg_column_size) | 520 (4 x 128 + 8) |
| Tabela (heap) | 28 MB |
| Índice B-tree da chave primária | 1112 kB |
| 200 vetores de 1536 dimensões (6152 bytes cada): heap / TOAST | 16 kB / 1600 kB |

## 2. Índices e processamento de consultas: conjunto aleatório

50 consultas de 10 vizinhos mais próximos (distância L2). Recall@10: fração dos 10 vizinhos exatos que o índice devolveu. Latência: mediana por consulta, ida e volta local.

| Estratégia | Criação | Tamanho | Recall@10 | Latência |
|---|---|---|---|---|
| Exata (Seq Scan + ordenação) | - | - | 1.00 | 19.9 ms |
| HNSW, ef_search = 40 | 13.9 s | 40 MB | 0.38 | 1.8 ms |
| HNSW, ef_search = 100 | 13.9 s | 40 MB | 0.57 | 2.7 ms |
| IVFFlat, lists = 50, probes = 1 | 1.0 s | 26 MB | 0.08 | 0.9 ms |
| IVFFlat, lists = 50, probes = 7 | 1.0 s | 26 MB | 0.36 | 2.5 ms |

Filtro `categoria = 3` (~10% das linhas) com HNSW e `ef_search = 40`: a consulta pediu 10 e recebeu 6 linhas, porque o filtro é aplicado depois da varredura do índice. Com `hnsw.iterative_scan = strict_order` (pgvector 0.8.0+), recebeu 10.

## 2. Índices e processamento de consultas: conjunto grupos

50 consultas de 10 vizinhos mais próximos (distância L2). Recall@10: fração dos 10 vizinhos exatos que o índice devolveu. Latência: mediana por consulta, ida e volta local.

| Estratégia | Criação | Tamanho | Recall@10 | Latência |
|---|---|---|---|---|
| Exata (Seq Scan + ordenação) | - | - | 1.00 | 13.4 ms |
| HNSW, ef_search = 40 | 5.4 s | 40 MB | 0.97 | 1.0 ms |
| HNSW, ef_search = 100 | 5.4 s | 40 MB | 0.98 | 1.2 ms |
| IVFFlat, lists = 50, probes = 1 | 0.8 s | 26 MB | 1.00 | 1.3 ms |
| IVFFlat, lists = 50, probes = 7 | 0.8 s | 26 MB | 1.00 | 6.3 ms |

Filtro `categoria = 3` (~10% das linhas) com HNSW e `ef_search = 40`: a consulta pediu 10 e recebeu 2 linhas, porque o filtro é aplicado depois da varredura do índice. Com `hnsw.iterative_scan = strict_order` (pgvector 0.8.0+), recebeu 10.

## 3. Transações e durabilidade

| Medida | Valor |
|---|---|
| WAL gerado por 1000 INSERTs com índice HNSW | 2438 kB |
| WAL gerado pelos mesmos 1000 INSERTs sem índice vetorial | 651 kB |
| Outra sessão viu o vetor antigo durante o UPDATE não confirmado (MVCC) | sim |
| Depois do ROLLBACK, o vetor voltou ao original | sim |
