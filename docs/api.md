# API do pgvector: carga de dados, consulta e modificação (Parte B)

Fontes: README do pgvector 0.8.7 e a execução de `demo/parte-b/sql/01_api.sql` (saída completa em
`demo/parte-b/saidas/01_api.txt`), em 08/12/2026, no pgvector 0.8.7 sobre o PostgreSQL 18.7.

A ideia central: **o pgvector não tem API própria**. A "API" é o SQL do PostgreSQL, com um tipo de dado,
operadores, funções e métodos de índice a mais. Quem sabe SQL já sabe 90% da API. Bancos vetoriais
especializados (Qdrant, Milvus, Pinecone, Chroma) oferecem uma API REST/gRPC ou um SDK com operações como
`upsert`, `search` e `delete` sobre "coleções", e um filtro de metadados com sintaxe própria.

## 1. Instalação e catálogo

```sql
CREATE EXTENSION vector;                 -- como qualquer extensão (pg_trgm, PostGIS...)
```

A extensão registra no catálogo do PostgreSQL os tipos `vector`, `halfvec` e `sparsevec` (em `pg_type`), os
métodos de acesso `hnsw` e `ivfflat` (em `pg_am`, ao lado de `btree`, `hash` e `gin`) e 14 *operator
classes* para o HNSW (uma por tipo e distância: `vector_l2_ops`, `vector_cosine_ops`, `halfvec_ip_ops`,
`bit_hamming_ops`...). É o mecanismo de extensibilidade do PostgreSQL visto em sala (tipos, operadores e
índices definidos pelo usuário), e não um motor novo.

## 2. Tipos

| Tipo | Literal | Armazenamento | Limite |
|---|---|---|---|
| `vector(n)` | `'[1, 2, 3]'` | 4 bytes por elemento + 8 | 16.000 dimensões (índice: 2.000) |
| `halfvec(n)` | `'[1, 2, 3]'` | 2 bytes por elemento + 8 | 16.000 (índice: 4.000) |
| `sparsevec(n)` | `'{1:1.5, 3:2}/5'` | só os não nulos | 1.000 não nulos no índice |
| `bit(n)` | `'101'` | 1 bit por elemento | índice: 64.000 |

Também há conversão de e para array (`ARRAY[1,2,3]::real[]::vector`). A dimensão faz parte do tipo, e o SGBD
verifica como verifica um `varchar(10)`:

```text
SELECT '[1, 2, 3]'::vector(2);   ERROR:  expected 2 dimensions, not 3
SELECT '[1, NaN, 3]'::vector;    ERROR:  NaN not allowed in vector
```

## 3. Definição de dados

O vetor é uma coluna comum: convive com chave primária, `CHECK`, `NOT NULL` e chave estrangeira.

```sql
CREATE TABLE produtos (
    id        bigint PRIMARY KEY,
    nome      text NOT NULL,
    categoria text NOT NULL,
    preco     numeric(8, 2) CHECK (preco > 0),
    embedding vector(3) NOT NULL
);
ALTER TABLE produtos ALTER COLUMN embedding TYPE halfvec(3);   -- trocar a precisão é DDL normal
```

Na demo com dados reais, `trechos.capitulo` é chave estrangeira para `capitulos`, e `paragrafos.trecho_id`
referencia `trechos` com `ON DELETE CASCADE`.

## 4. Carga de dados

| Forma | Exemplo | Quando usar |
|---|---|---|
| `INSERT` com literal | `INSERT INTO produtos VALUES (1, 'maçã', 'fruta', 3.50, '[1, 1, 0]')` | poucos registros |
| `COPY` (texto/CSV) | `COPY produtos FROM STDIN WITH (FORMAT csv)` | arquivos |
| `COPY` binário pelo driver | `copia.set_types([..., "vector"]); copia.write_row(...)` (psycopg 3) | carga em massa; usado em `preparar.py` e `carregar.py` |
| gerado em SQL | `ARRAY[random(), random(), random()]::real[]::vector` | dados sintéticos |
| upsert | `INSERT ... ON CONFLICT (id) DO UPDATE SET embedding = EXCLUDED.embedding` | sincronizar com a origem |

Medido na parte A: 50 mil vetores de 128 dimensões em 1,9 s com `COPY` binário.

**Drivers.** Qualquer driver do PostgreSQL funciona; as bibliotecas `pgvector-*` (Python, Java, Go, Node,
Ruby, C#...) só registram a conversão do tipo. Em Python:

```python
import psycopg
from pgvector.psycopg import register_vector

c = psycopg.connect(URL)
register_vector(c)                         # numpy.ndarray <-> vector
c.execute("SELECT id FROM itens ORDER BY embedding <-> %s LIMIT 5", (vetor_numpy,))
```

**Contraste.** O pgvector **não gera embeddings**: o vetor chega pronto da aplicação (na demo, o modelo
`multilingual-e5-small` roda em Python). Alguns bancos especializados recebem o texto e chamam o modelo
sozinhos.

## 5. Consulta

**Operadores de distância** (quanto menor, mais parecido):

| Operador | Distância | Função equivalente | Operator class do índice |
|---|---|---|---|
| `<->` | L2 (euclidiana) | `l2_distance` | `vector_l2_ops` |
| `<=>` | cosseno | `cosine_distance` | `vector_cosine_ops` |
| `<#>` | produto interno **negativo** | `inner_product` (sem o sinal) | `vector_ip_ops` |
| `<+>` | L1 (Manhattan) | `l1_distance` | `vector_l1_ops` |
| `<~>` | Hamming (em `bit`) | `hamming_distance` | `bit_hamming_ops` |
| `<%>` | Jaccard (em `bit`) | `jaccard_distance` | `bit_jaccard_ops` |

O `<#>` é negativo porque o PostgreSQL só percorre índices em ordem **crescente**: o maior produto interno vira
a menor "distância".

**A consulta típica**, k vizinhos mais próximos, é um `ORDER BY ... LIMIT`:

```sql
SELECT nome, embedding <=> '[1, 1, 0]' AS distancia
FROM produtos
ORDER BY embedding <=> '[1, 1, 0]'
LIMIT 3;
-- maçã 0.000 | banana 0.004 | abacaxi 0.012
```

Na demo real, o vetor da pergunta vem de outra tabela, por subconsulta, sem sair do SQL:

```sql
SELECT t.artigo, t.embedding <=> p.embedding AS distancia
FROM trechos t, perguntas p WHERE p.id = 'trancamento'
ORDER BY t.embedding <=> p.embedding LIMIT 3;
-- Art. 72 (0.126), Art. 73 (0.128), Art. 74 (0.130)
```

**Funções e agregados.** `vector_dims`, `vector_norm`, `l2_normalize`, `subvector`, `binary_quantize`,
aritmética elemento a elemento (`+`, `-`, `*`) e os agregados `avg()` e `sum()`. Exemplo: o centróide de cada
categoria é `SELECT categoria, avg(embedding) FROM produtos GROUP BY categoria`.

## 6. Modificação

Tudo é DML comum, com `RETURNING`, dentro de transação:

```sql
UPDATE produtos SET embedding = '[0.9, 0.9, 0.1]', preco = preco * 1.1 WHERE nome = 'maçã';
UPDATE produtos SET embedding = l2_normalize(embedding) WHERE categoria = 'outro';   -- expressão sobre o vetor
DELETE FROM produtos WHERE categoria = 'outro';
```

Atualizar um vetor e o que isso custa por dentro: ver `docs/funcionalidades.md`, seção 4.

## 7. Índices e parâmetros

```sql
CREATE INDEX ON produtos USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);
CREATE INDEX ON itens USING ivfflat (embedding vector_l2_ops) WITH (lists = 100);
CREATE INDEX ON trechos USING hnsw (embedding vector_cosine_ops) WHERE capitulo = 'Capítulo IV';  -- parcial
```

Regras: o índice só é usado se a consulta tiver `ORDER BY <mesmo operador da operator class> LIMIT k`, em ordem
crescente. Os parâmetros de busca são variáveis de configuração (GUCs) do PostgreSQL:

| Parâmetro | Padrão | Efeito |
|---|---|---|
| `hnsw.ef_search` | 40 | tamanho da lista de candidatos (mais = mais recall, mais lento) |
| `hnsw.iterative_scan` | `off` | `strict_order` / `relaxed_order`: continua a busca até completar o LIMIT com filtro |
| `ivfflat.probes` | 1 | quantas listas visitar |
| `ivfflat.iterative_scan` | `off` | `relaxed_order`: o mesmo, para o IVFFlat |

`SET` vale para a sessão; `SET LOCAL`, só para a transação.

## Resumo para um slide

| | SGBD vetorial especializado (típico) | pgvector |
|---|---|---|
| Interface | REST/gRPC, SDK próprio | SQL, qualquer driver do PostgreSQL |
| Unidade | coleção de pontos (id, vetor, payload JSON) | tabela com colunas tipadas, uma delas `vector` |
| Carga | `upsert` em lote | `INSERT`, `COPY`, `ON CONFLICT` |
| Busca | `search(vetor, k, filtro)` | `ORDER BY embedding <=> q LIMIT k` + `WHERE` |
| Esquema | payload sem esquema | DDL, tipos, restrições, chaves estrangeiras |

## Perguntas que podem cair

- **Qual é a linguagem de consulta?** SQL. O pgvector só acrescenta o tipo, os operadores e as funções.
- **Como se carregam muitos vetores?** `COPY` binário (o driver serializa o vetor); depois cria-se o índice, que
  é mais rápido do que inserir com o índice já criado.
- **Por que o `<#>` é negativo?** Porque o índice só é percorrido em ordem crescente.
- **Quem gera o embedding?** A aplicação. O banco só guarda e compara vetores.
- **O que acontece se eu inserir um vetor com a dimensão errada?** Erro, como em qualquer violação de tipo.
