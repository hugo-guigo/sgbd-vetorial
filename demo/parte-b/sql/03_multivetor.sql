-- =====================================================================================
-- 03. Consultas com múltiplos vetores (multi-vector queries)
-- O pgvector não tem um recurso "multi-vector" pronto (como Milvus, Qdrant ou Vespa têm). Ele não precisa:
-- cada caso vira SQL comum (várias colunas, tabela filha, agregação, CTE). O custo: o índice HNSW só acelera
-- UM "ORDER BY distância LIMIT k" por vez; combinações de distâncias precisam de candidatos + reordenação.
-- Três casos: (A) vários vetores na consulta, (B) vários vetores por linha, (C) vários vetores por documento.
-- =====================================================================================
\pset null '(nulo)'

-- =====================================================================================
-- (A) VÁRIOS VETORES NA CONSULTA: "quero o que fala de nota E de frequência" (critérios de aprovação)
-- =====================================================================================

-- A1. Média dos vetores da consulta: um vetor só, então um único ORDER BY que o índice atende.
SELECT t.artigo, round((t.embedding <=> q.v)::numeric, 3) AS distancia, left(t.texto, 70) AS inicio
FROM trechos t,
     (SELECT avg(embedding) AS v FROM perguntas WHERE id IN ('nota', 'frequencia')) q
ORDER BY t.embedding <=> q.v
LIMIT 5;

-- A2. Soma das distâncias (o artigo precisa estar perto das DUAS perguntas). A expressão combina duas distâncias,
--     então nenhum índice responde: o plano é Seq Scan + Sort em todas as linhas (exato).
SELECT t.artigo,
       round((t.embedding <=> n.embedding)::numeric, 3) AS d_nota,
       round((t.embedding <=> f.embedding)::numeric, 3) AS d_freq,
       round(((t.embedding <=> n.embedding) + (t.embedding <=> f.embedding))::numeric, 3) AS soma
FROM trechos t, perguntas n, perguntas f
WHERE n.id = 'nota' AND f.id = 'frequencia'
ORDER BY (t.embedding <=> n.embedding) + (t.embedding <=> f.embedding)
LIMIT 5;

EXPLAIN (COSTS OFF)
SELECT t.artigo FROM trechos t, perguntas n, perguntas f
WHERE n.id = 'nota' AND f.id = 'frequencia'
ORDER BY (t.embedding <=> n.embedding) + (t.embedding <=> f.embedding) LIMIT 5;

-- A3. "OU": o melhor de cada pergunta, fundido por Reciprocal Rank Fusion (RRF). Cada ramo é um kNN que usa o
--     índice; a fusão é SQL comum (UNION ALL + GROUP BY). Pontuação RRF = soma de 1 / (60 + posição).
WITH ranking AS (
    SELECT p.id AS pergunta, v.trecho_id, v.pos
    FROM perguntas p
    CROSS JOIN LATERAL (
        SELECT t.id AS trecho_id, row_number() OVER (ORDER BY t.embedding <=> p.embedding) AS pos
        FROM trechos t ORDER BY t.embedding <=> p.embedding LIMIT 10
    ) v
    WHERE p.id IN ('nota', 'frequencia')
)
SELECT t.id, round(sum(1.0 / (60 + pos)), 4) AS rrf, string_agg(pergunta || ' #' || pos, ', ' ORDER BY pergunta) AS de_onde
FROM ranking r JOIN trechos t ON t.id = r.trecho_id
GROUP BY t.id
ORDER BY rrf DESC
LIMIT 6;

-- =====================================================================================
-- (B) VÁRIOS VETORES POR LINHA: o vetor do artigo e o vetor do título do capítulo (tabela capitulos)
--     score = 0,5 x distância(artigo) + 0,5 x distância(título do capítulo). Os pesos são escolha da aplicação.
--     Pergunta: "Posso cancelar uma disciplina porque comecei um estágio?"
-- =====================================================================================

-- B1. Exato: calcula a combinação para todas as linhas. Compare com a coluna pos_so_artigo.
SELECT t.artigo, t.capitulo,
       rank() OVER (ORDER BY t.embedding <=> p.embedding) AS pos_so_artigo,
       round((t.embedding <=> p.embedding)::numeric, 3) AS d_artigo,
       round((c.embedding_titulo <=> p.embedding)::numeric, 3) AS d_titulo,
       round((0.5 * (t.embedding <=> p.embedding) + 0.5 * (c.embedding_titulo <=> p.embedding))::numeric, 3) AS score
FROM trechos t JOIN capitulos c USING (capitulo), perguntas p
WHERE p.id = 'estagio'
ORDER BY 0.5 * (t.embedding <=> p.embedding) + 0.5 * (c.embedding_titulo <=> p.embedding)
LIMIT 5;
-- Os Arts. 28 e 29 (estágio, Capítulo I, "Da Organização dos Cursos") saem do topo e sobem os do Capítulo III,
-- cujo título fala em "Cancelamento": o título dá contexto que o texto do artigo sozinho não tem. Mas o Art. 115
-- (exclusão do estudante) também sobe, para 1º: o peso é um botão a calibrar, não uma melhora garantida.

-- B2. Padrão para tabelas grandes: candidatos pelo índice (k maior, aqui 30) e reordenação pela combinação.
--     É aproximado: um artigo fora dos 30 candidatos nunca aparece, mesmo que o título o salvasse.
WITH q AS (SELECT embedding FROM perguntas WHERE id = 'estagio'),
candidatos AS (
    SELECT t.id, t.artigo, t.capitulo, t.embedding <=> q.embedding AS d_artigo
    FROM trechos t, q ORDER BY t.embedding <=> q.embedding LIMIT 30
)
SELECT ca.artigo, ca.capitulo,
       round((0.5 * ca.d_artigo + 0.5 * (c.embedding_titulo <=> q.embedding))::numeric, 3) AS score
FROM candidatos ca JOIN capitulos c USING (capitulo), q
ORDER BY score
LIMIT 5;

-- =====================================================================================
-- (C) VÁRIOS VETORES POR DOCUMENTO: um vetor por parágrafo/inciso (tabela paragrafos, 584 linhas)
--     O artigo vale pelo seu parágrafo mais próximo (MaxSim): GROUP BY trecho + min(distância).
-- =====================================================================================

-- C1. Um vetor por artigo (o de sempre): "Quantas vezes posso reprovar na mesma disciplina?"
SELECT t.artigo, round((t.embedding <=> p.embedding)::numeric, 3) AS distancia, left(t.texto, 80) AS inicio
FROM trechos t, perguntas p WHERE p.id = 'reprovacao'
ORDER BY t.embedding <=> p.embedding LIMIT 4;

-- C2. Vários vetores por artigo: o melhor parágrafo de cada artigo, e qual parágrafo foi.
--     Artigos longos misturam assuntos e o vetor único "dilui" o inciso que interessa. Aqui, do 2º ao 4º lugar
--     entram incisos sobre reprovação (Arts. 64, 115 e 71) no lugar das revisões de frequência e de nota (89, 85).
SELECT t.artigo, round(m.distancia::numeric, 3) AS melhor_paragrafo, left(m.texto, 80) AS paragrafo
FROM (
    SELECT DISTINCT ON (pa.trecho_id) pa.trecho_id, pa.texto, pa.embedding <=> p.embedding AS distancia
    FROM paragrafos pa, perguntas p WHERE p.id = 'reprovacao'
    ORDER BY pa.trecho_id, pa.embedding <=> p.embedding
) m JOIN trechos t ON t.id = m.trecho_id
ORDER BY m.distancia
LIMIT 4;

-- C3. O mesmo usando o índice HNSW de paragrafos: 20 parágrafos candidatos, agrupados por artigo.
--     Pergunta sobre gestante: o artigo certo (117) e, de quebra, o parágrafo exato (§ 5º) para mandar ao LLM.
WITH q AS (SELECT embedding FROM perguntas WHERE id = 'gestante'),
cand AS (SELECT pa.trecho_id, pa.texto, pa.embedding <=> q.embedding AS d FROM paragrafos pa, q
         ORDER BY pa.embedding <=> q.embedding LIMIT 20)
SELECT t.artigo, round(min(d)::numeric, 3) AS melhor, count(*) AS entre_os_20,
       left((array_agg(cand.texto ORDER BY d))[1], 70) AS melhor_paragrafo
FROM cand JOIN trechos t ON t.id = cand.trecho_id
GROUP BY t.artigo ORDER BY melhor LIMIT 4;

-- C4. Interação tardia (estilo ColBERT): várias perguntas x vários parágrafos.
--     score(artigo) = soma, para cada pergunta, da menor distância a um parágrafo do artigo.
WITH melhor AS (
    SELECT pa.trecho_id, p.id AS pergunta, min(pa.embedding <=> p.embedding) AS d
    FROM paragrafos pa, perguntas p
    WHERE p.id IN ('nota', 'frequencia')
    GROUP BY pa.trecho_id, p.id
)
SELECT t.artigo, round(sum(d)::numeric, 3) AS soma_maxsim,
       string_agg(pergunta || '=' || round(d::numeric, 3), ', ' ORDER BY pergunta) AS por_pergunta
FROM melhor JOIN trechos t ON t.id = melhor.trecho_id
GROUP BY t.artigo
HAVING count(*) = 2
ORDER BY soma_maxsim
LIMIT 5;
