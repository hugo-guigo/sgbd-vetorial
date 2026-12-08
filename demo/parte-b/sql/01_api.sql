-- =====================================================================================
-- 01. API do pgvector: a "API" é o SQL do PostgreSQL, com um tipo, operadores e funções novos
-- Rodar: ./rodar.sh 01   (ou colar no psql: docker compose exec db psql -U sgbd -d vetorial)
-- =====================================================================================
\pset null '(nulo)'

-- ---------- 1. Instalar: uma extensão, como qualquer outra do PostgreSQL ----------
CREATE EXTENSION IF NOT EXISTS vector;
SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';

-- O que a extensão acrescentou ao catálogo: tipos e métodos de acesso de índice.
SELECT typname FROM pg_type WHERE typname IN ('vector', 'halfvec', 'sparsevec') ORDER BY 1;
SELECT amname, amtype FROM pg_am WHERE amname IN ('btree', 'hash', 'gin', 'hnsw', 'ivfflat') ORDER BY 1;

-- ---------- 2. Tipos e literais ----------
SELECT '[1, 2, 3]'::vector                          AS vector,     -- float de 4 bytes por elemento
       '[1, 2, 3]'::halfvec                         AS halfvec,    -- float de 2 bytes (0.7.0+)
       '{1:1.5, 3:2}/5'::sparsevec                  AS sparsevec,  -- só os não nulos: {índice:valor}/dimensões
       ARRAY[1, 2, 3]::real[]::vector               AS de_array,   -- conversão de/para array do PostgreSQL
       '[1, 2, 3]'::vector::real[]                  AS para_array;

-- A dimensão faz parte do tipo, e o SGBD verifica, como verifica um varchar(10):
SELECT '[1, 2, 3]'::vector(2);                      -- ERRO esperado: dimensão errada
SELECT '[1, NaN, 3]'::vector;                       -- ERRO esperado: só valores finitos

-- ---------- 3. Definição de dados (DDL): o vetor é uma coluna comum ----------
DROP TABLE IF EXISTS produtos;
CREATE TABLE produtos (
    id        bigint PRIMARY KEY,
    nome      text NOT NULL,
    categoria text NOT NULL,
    preco     numeric(8, 2) CHECK (preco > 0),      -- restrições normais convivem com o vetor
    embedding vector(3) NOT NULL
);

-- ---------- 4. Carga de dados ----------
-- (a) INSERT com literal
INSERT INTO produtos VALUES
    (1, 'maçã',    'fruta',   3.50, '[1, 1, 0]'),
    (2, 'banana',  'fruta',   2.00, '[1, 0.9, 0.1]'),
    (3, 'cenoura', 'legume',  4.00, '[0.2, 1, 0.8]'),
    (4, 'alface',  'verdura', 2.50, '[0, 0.4, 1]');

-- (b) COPY: carga em massa (texto aqui; os scripts Python usam COPY binário, ver preparar.py)
COPY produtos (id, nome, categoria, preco, embedding) FROM STDIN WITH (FORMAT csv);
5,abacaxi,fruta,7.90,"[0.9, 1, 0.2]"
6,tomate,legume,6.00,"[0.6, 0.8, 0.6]"
\.

-- (c) gerar vetores dentro do próprio SQL (semente fixa para a saída ser sempre a mesma)
SELECT setseed(0.42);
INSERT INTO produtos
SELECT 6 + g, 'sintético ' || g, 'outro', 1.00, ARRAY[random(), random(), random()]::real[]::vector
FROM generate_series(1, 3) g;

SELECT id, nome, categoria, preco, embedding FROM produtos ORDER BY id;

-- ---------- 5. Consulta: operadores de distância ----------
--   <->  L2 (euclidiana)    <=>  cosseno    <#>  produto interno NEGATIVO    <+>  L1 (Manhattan)
SELECT nome,
       embedding <-> '[1, 1, 0]' AS l2,
       embedding <=> '[1, 1, 0]' AS cosseno,
       embedding <#> '[1, 1, 0]' AS prod_interno_neg,
       embedding <+> '[1, 1, 0]' AS l1
FROM produtos WHERE id <= 6 ORDER BY embedding <-> '[1, 1, 0]';

-- A consulta típica: k vizinhos mais próximos = ORDER BY distância LIMIT k
SELECT nome, round((embedding <=> '[1, 1, 0]')::numeric, 3) AS distancia
FROM produtos ORDER BY embedding <=> '[1, 1, 0]' LIMIT 3;

-- Funções equivalentes aos operadores e utilitárias
SELECT l2_distance(embedding, '[1,1,0]')   AS l2,
       cosine_distance(embedding, '[1,1,0]') AS cos,
       inner_product(embedding, '[1,1,0]')  AS ip,      -- sem o sinal trocado
       vector_dims(embedding)               AS dims,
       round(vector_norm(embedding)::numeric, 3) AS norma,
       l2_normalize(embedding)              AS normalizado,
       subvector(embedding, 1, 2)           AS primeiras_2
FROM produtos WHERE id = 3;

-- Aritmética e agregação: o "centro" de uma categoria
SELECT '[1,2,3]'::vector + '[1,1,1]' AS soma, '[1,2,3]'::vector * '[2,2,2]' AS produto_elemento;
SELECT categoria, avg(embedding) AS centroide, count(*) FROM produtos GROUP BY categoria ORDER BY 1;

-- Quantização: vetor -> bits; distância de Hamming (<~>) e Jaccard (<%>) em bit
SELECT nome, binary_quantize(embedding) AS bits,
       binary_quantize(embedding) <~> binary_quantize('[1,1,0]'::vector) AS hamming
FROM produtos WHERE id <= 6 ORDER BY id;

-- ---------- 6. Modificação ----------
UPDATE produtos SET embedding = '[0.9, 0.9, 0.1]', preco = preco * 1.1 WHERE nome = 'maçã'
RETURNING id, nome, preco, embedding;

UPDATE produtos SET embedding = l2_normalize(embedding) WHERE categoria = 'outro'   -- expressão sobre o vetor
RETURNING id, round(vector_norm(embedding)::numeric, 3) AS nova_norma;

-- "Upsert": insere ou, se a chave existir, atualiza o vetor
INSERT INTO produtos VALUES (2, 'banana', 'fruta', 2.20, '[1, 0.85, 0.15]')
ON CONFLICT (id) DO UPDATE SET embedding = EXCLUDED.embedding, preco = EXCLUDED.preco
RETURNING id, nome, preco, embedding;

DELETE FROM produtos WHERE categoria = 'outro' RETURNING id, nome;

-- Mudar o tipo da coluna (ex.: meia precisão para economizar espaço): DDL normal
ALTER TABLE produtos ALTER COLUMN embedding TYPE halfvec(3);
SELECT pg_column_size('[1,2,3]'::vector) AS bytes_vector, pg_column_size('[1,2,3]'::halfvec) AS bytes_halfvec;

-- ---------- 7. Índices e parâmetros de consulta ----------
-- Um índice por função de distância (operator class); a consulta precisa usar o MESMO operador.
CREATE INDEX produtos_hnsw ON produtos USING hnsw (embedding halfvec_cosine_ops) WITH (m = 16, ef_construction = 64);
CREATE INDEX produtos_categoria ON produtos (categoria);               -- B-tree comum na mesma tabela

SELECT opcname FROM pg_opclass c JOIN pg_am a ON a.oid = c.opcmethod
WHERE a.amname = 'hnsw' ORDER BY 1;

-- Parâmetros de consulta são GUCs do PostgreSQL (SET vale para a sessão; SET LOCAL para a transação)
SHOW hnsw.ef_search;
SHOW hnsw.iterative_scan;
SHOW ivfflat.probes;

-- ---------- 8. A mesma API sobre os dados reais (RGCG, 384 dimensões) ----------
-- O vetor da pergunta vem de outra tabela (perguntas), numa subconsulta: tudo em SQL.
SELECT t.artigo, t.capitulo, round((t.embedding <=> p.embedding)::numeric, 3) AS distancia, left(t.texto, 80) AS inicio
FROM trechos t, perguntas p
WHERE p.id = 'trancamento'
ORDER BY t.embedding <=> p.embedding
LIMIT 3;

DROP TABLE produtos;
