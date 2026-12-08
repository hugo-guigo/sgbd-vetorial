-- =====================================================================================
-- 04. Consultas híbridas: similaridade + filtros em atributos não vetoriais
-- No pgvector o filtro é um WHERE comum, com todo o SQL disponível (=, BETWEEN, IN, JOIN, subconsulta, texto).
-- Bancos especializados oferecem um "filtro de metadados" com linguagem própria e mais restrita.
-- A parte A (docs/arquitetura.md) mede o problema do filtro depois do índice em 50 mil vetores; aqui ele
-- aparece em pequena escala, junto das saídas.
-- =====================================================================================
\pset null '(nulo)'

-- ---------- 1. Filtro de igualdade, intervalo e junção ----------
-- "nota mínima", só no Capítulo IV
SELECT t.artigo, round((t.embedding <=> p.embedding)::numeric, 3) AS distancia, left(t.texto, 70) AS inicio
FROM trechos t, perguntas p
WHERE p.id = 'nota' AND t.capitulo = 'Capítulo IV'
ORDER BY t.embedding <=> p.embedding LIMIT 3;

-- intervalo num atributo comum + filtro numa tabela relacionada (só capítulos do meio do regulamento)
SELECT t.artigo, c.capitulo, round((t.embedding <=> p.embedding)::numeric, 3) AS distancia
FROM trechos t JOIN capitulos c USING (capitulo), perguntas p
WHERE p.id = 'frequencia' AND c.ordem BETWEEN 2 AND 4 AND t.artigo NOT BETWEEN 50 AND 60
ORDER BY t.embedding <=> p.embedding LIMIT 3;

-- Quem decide o caminho é o otimizador por custo: com o filtro seletivo (27 de 142 linhas) ele usa a B-tree
-- do capítulo e ordena só essas linhas pela distância (resultado exato), em vez do HNSW.
EXPLAIN (COSTS OFF)
SELECT t.artigo FROM trechos t, perguntas p
WHERE p.id = 'nota' AND t.capitulo = 'Capítulo IV'
ORDER BY t.embedding <=> p.embedding LIMIT 3;

-- ---------- 2. Texto + vetor: busca textual do PostgreSQL (tsvector, índice GIN) junto com a semântica ----------
-- (a) só palavras-chave: quem tem "segunda" E "chamada" (com radicais em português), ordenado por ts_rank
SELECT t.artigo, round(ts_rank(t.busca, q)::numeric, 3) AS rank_texto, left(t.texto, 60) AS inicio
FROM trechos t, plainto_tsquery('portuguese', 'segunda chamada') q
WHERE t.busca @@ q
ORDER BY ts_rank(t.busca, q) DESC LIMIT 5;

-- Acrescentando "doença", nenhum artigo tem as três palavras: a busca textual é booleana e não entende sinônimos.
SELECT count(*) AS artigos FROM trechos WHERE busca @@ plainto_tsquery('portuguese', 'segunda chamada doença');

-- (b) filtro textual + ordenação semântica: precisa conter "chamada"; a ordem vem do vetor
SELECT t.artigo, round((t.embedding <=> p.embedding)::numeric, 3) AS distancia, left(t.texto, 60) AS inicio
FROM trechos t, perguntas p
WHERE p.id = 'segunda_chamada' AND t.busca @@ to_tsquery('portuguese', 'chamada')
ORDER BY t.embedding <=> p.embedding LIMIT 5;

-- (c) fusão RRF (busca híbrida "de verdade"): um ranking textual (com OR entre as palavras) e um vetorial,
--     somados por 1/(60 + posição). Quem aparece bem nos dois sobe.
WITH p AS (SELECT embedding FROM perguntas WHERE id = 'segunda_chamada'),
q AS (SELECT to_tsquery('portuguese', 'segunda | chamada | doença | prova') AS q),
texto AS (
    SELECT t.id, row_number() OVER (ORDER BY ts_rank(t.busca, q.q) DESC) AS pos
    FROM trechos t, q WHERE t.busca @@ q.q
    ORDER BY ts_rank(t.busca, q.q) DESC LIMIT 20
),
vetor AS (
    SELECT t.id, row_number() OVER (ORDER BY t.embedding <=> p.embedding) AS pos
    FROM trechos t, p ORDER BY t.embedding <=> p.embedding LIMIT 20
)
SELECT t.artigo, round(coalesce(1.0 / (60 + tx.pos), 0) + coalesce(1.0 / (60 + v.pos), 0), 4) AS rrf,
       tx.pos AS pos_texto, v.pos AS pos_vetor, left(t.texto, 50) AS inicio
FROM texto tx FULL JOIN vetor v USING (id) JOIN trechos t USING (id)
ORDER BY rrf DESC LIMIT 6;

-- ---------- 3. O filtro depois do índice (índice aproximado) ----------
-- Tabela paragrafos (584). Filtro: só os "Parágrafo único" (texto LIKE ...), sem índice.
-- O vetor da consulta vem de uma subconsulta escalar: o executor a calcula uma vez e o HNSW a usa como constante.
SELECT count(*) AS paragrafos_unicos, round(100.0 * count(*) / (SELECT count(*) FROM paragrafos), 1) AS pct
FROM paragrafos WHERE texto LIKE 'Parágrafo único%';

-- Exato (sem índice vetorial): pediu 5, recebe 5.
SELECT count(*) AS exata FROM (
    SELECT 1 FROM paragrafos pa
    WHERE pa.texto LIKE 'Parágrafo único%'
    ORDER BY pa.embedding <=> (SELECT embedding FROM perguntas WHERE id = 'trancamento') LIMIT 5) s;

-- Forçando o HNSW com ef_search = 10: o índice entrega ~10 candidatos, o WHERE descarta quase todos.
BEGIN;
SET LOCAL enable_seqscan = off;
SET LOCAL hnsw.ef_search = 10;
SELECT count(*) AS com_hnsw FROM (
    SELECT 1 FROM paragrafos pa
    WHERE pa.texto LIKE 'Parágrafo único%'
    ORDER BY pa.embedding <=> (SELECT embedding FROM perguntas WHERE id = 'trancamento') LIMIT 5) s;

EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF, BUFFERS OFF)
SELECT pa.id FROM paragrafos pa
WHERE pa.texto LIKE 'Parágrafo único%'
ORDER BY pa.embedding <=> (SELECT embedding FROM perguntas WHERE id = 'trancamento') LIMIT 5;

-- Busca iterativa (0.8.0+): o índice continua a varredura até completar o LIMIT.
SET LOCAL hnsw.iterative_scan = relaxed_order;   -- strict_order garante a ordem exata das distâncias
SELECT count(*) AS com_busca_iterativa FROM (
    SELECT 1 FROM paragrafos pa
    WHERE pa.texto LIKE 'Parágrafo único%'
    ORDER BY pa.embedding <=> (SELECT embedding FROM perguntas WHERE id = 'trancamento') LIMIT 5) s;
COMMIT;

-- ---------- 4. Índice parcial: um HNSW só para as linhas de um filtro frequente ----------
-- Recurso do PostgreSQL (CREATE INDEX ... WHERE) que funciona também para índices vetoriais.
CREATE INDEX trechos_hnsw_cap4 ON trechos USING hnsw (embedding vector_cosine_ops) WHERE capitulo = 'Capítulo IV';

-- Com 142 linhas o otimizador prefere a B-tree do capítulo. Para ver o índice parcial em uso, apagamos a B-tree
-- DENTRO de uma transação: no PostgreSQL até o DDL é transacional, e o ROLLBACK traz o índice de volta.
BEGIN;
DROP INDEX trechos_capitulo_idx;
SET LOCAL enable_seqscan = off;
EXPLAIN (COSTS OFF)
SELECT t.artigo FROM trechos t
WHERE t.capitulo = 'Capítulo IV'
ORDER BY t.embedding <=> (SELECT embedding FROM perguntas WHERE id = 'nota') LIMIT 3;
-- Repare: não há "Filter" no plano. O índice só contém linhas do Capítulo IV, então tudo o que ele entrega já
-- satisfaz o WHERE: sem o problema do filtro depois do índice (seção 3).
ROLLBACK;

SELECT indexrelid::regclass AS indice, pg_size_pretty(pg_relation_size(indexrelid)) AS tamanho
FROM pg_index WHERE indrelid = 'trechos'::regclass ORDER BY 1;

DROP INDEX trechos_hnsw_cap4;
