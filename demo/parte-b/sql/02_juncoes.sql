-- =====================================================================================
-- 02. Junções: o vetor participa de JOINs como qualquer outra coluna
-- Contraste: SGBDs vetoriais especializados (Pinecone, Qdrant, Milvus, Chroma) em geral não têm JOIN;
-- a aplicação busca numa coleção e completa os dados em outra consulta (ou guarda tudo desnormalizado).
-- =====================================================================================
\pset null '(nulo)'

-- ---------- 1. Junção relacional + ordenação por similaridade ----------
-- trechos (com vetor) JOIN capitulos (tabela comum, chave estrangeira) JOIN perguntas (vetor da consulta)
SELECT t.artigo, c.capitulo, left(c.titulo, 45) AS titulo_do_capitulo,
       round((t.embedding <=> p.embedding)::numeric, 3) AS distancia
FROM trechos t
JOIN capitulos c ON c.capitulo = t.capitulo
JOIN perguntas p ON p.id = 'frequencia'
ORDER BY t.embedding <=> p.embedding
LIMIT 5;

-- ---------- 2. Junção de vizinhos mais próximos (kNN join) com LATERAL ----------
-- Para CADA pergunta, os 2 artigos mais parecidos. O LATERAL roda a subconsulta uma vez por linha externa,
-- e cada execução é um "ORDER BY distância LIMIT k", que o índice HNSW sabe responder.
SELECT p.id AS pergunta, v.artigo, v.distancia
FROM perguntas p
CROSS JOIN LATERAL (
    SELECT t.artigo, round((t.embedding <=> p.embedding)::numeric, 3) AS distancia
    FROM trechos t
    ORDER BY t.embedding <=> p.embedding
    LIMIT 2
) v
ORDER BY p.id, v.distancia;

-- Plano: laço aninhado; do lado de dentro, o planejador escolhe pelo custo (tabela pequena: Seq Scan + Sort).
EXPLAIN (COSTS OFF)
SELECT p.id, v.artigo FROM perguntas p
CROSS JOIN LATERAL (SELECT t.artigo FROM trechos t ORDER BY t.embedding <=> p.embedding LIMIT 2) v;

-- Forçando o índice (como aconteceria com milhares de linhas): Index Scan no HNSW, uma vez por pergunta.
SET enable_seqscan = off;
EXPLAIN (COSTS OFF)
SELECT p.id, v.artigo FROM perguntas p
CROSS JOIN LATERAL (SELECT t.artigo FROM trechos t ORDER BY t.embedding <=> p.embedding LIMIT 2) v;
RESET enable_seqscan;

-- ---------- 3. Junção por similaridade (theta-join com distância) ----------
-- Pares de artigos quase iguais: a condição de junção é "distância < limiar", não igualdade.
SELECT a.artigo AS artigo_a, b.artigo AS artigo_b, round((a.embedding <=> b.embedding)::numeric, 3) AS distancia,
       left(a.texto, 50) AS texto_a, left(b.texto, 50) AS texto_b
FROM trechos a
JOIN trechos b ON a.id < b.id AND a.embedding <=> b.embedding < 0.06
ORDER BY distancia
LIMIT 6;

-- Plano: nenhum índice acelera a condição de distância. Hash join e merge join precisam de igualdade; a B-tree,
-- de ordem total (aqui ela só enumera b.id > a.id); o HNSW só responde "ORDER BY distância LIMIT k".
-- Resultado: laço aninhado que calcula a distância para todos os pares (~n²/2 = 10 mil para 142 linhas).
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT a.id, b.id FROM trechos a JOIN trechos b ON a.id < b.id AND a.embedding <=> b.embedding < 0.06;

-- Reescrita que usa o índice: para cada artigo, os k vizinhos (LATERAL), e só então o limiar.
SET enable_seqscan = off;
EXPLAIN (COSTS OFF)
SELECT a.id, v.id FROM trechos a
CROSS JOIN LATERAL (SELECT b.id, b.embedding FROM trechos b WHERE b.id <> a.id
                    ORDER BY b.embedding <=> a.embedding LIMIT 3) v
WHERE a.embedding <=> v.embedding < 0.06;

-- Mas o índice é aproximado e o k limita os pares por artigo: compare quantos pares cada forma acha.
SELECT 'força bruta (exata)' AS forma, count(*) AS pares
FROM trechos a JOIN trechos b ON a.id < b.id AND a.embedding <=> b.embedding < 0.06
UNION ALL
SELECT 'LATERAL k=3 com HNSW', count(DISTINCT least(a.id, v.id) || '|' || greatest(a.id, v.id))
FROM trechos a
CROSS JOIN LATERAL (SELECT b.id, b.embedding FROM trechos b WHERE b.id <> a.id
                    ORDER BY b.embedding <=> a.embedding LIMIT 3) v
WHERE a.embedding <=> v.embedding < 0.06;
RESET enable_seqscan;

-- ---------- 4. Junção + agregação: centróide de cada capítulo ----------
-- avg() de vetores dá o "centro" do capítulo; comparar a pergunta com os centros sugere em que capítulo procurar
-- (é a mesma ideia do IVFFlat: comparar com centróides e só depois com os vetores). É um palpite grosseiro:
-- a resposta sobre nota mínima está no Capítulo IV, mas o centro mais próximo é o do Capítulo III.
WITH centros AS (
    SELECT capitulo, avg(embedding) AS centro, count(*) AS artigos
    FROM trechos GROUP BY capitulo
)
SELECT p.id AS pergunta, c.capitulo, left(c.titulo, 45) AS capitulo_mais_proximo,
       round((ce.centro <=> p.embedding)::numeric, 3) AS distancia
FROM perguntas p
CROSS JOIN LATERAL (SELECT * FROM centros ORDER BY centro <=> p.embedding LIMIT 1) ce
JOIN capitulos c ON c.capitulo = ce.capitulo
ORDER BY p.id;

-- ---------- 5. Integridade referencial vale para a tabela com vetores ----------
-- trechos.capitulo é chave estrangeira para capitulos: o SGBD recusa um artigo de um capítulo inexistente.
INSERT INTO trechos (id, capitulo, titulo_capitulo, artigo, pagina, texto, embedding)
SELECT 'teste', 'Capítulo XCIX', '?', 999, 1, 'artigo órfão', embedding FROM trechos LIMIT 1;  -- ERRO esperado
