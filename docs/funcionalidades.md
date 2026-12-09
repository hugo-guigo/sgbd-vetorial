# Principais funcionalidades do pgvector, em contraste com o relacional (Parte B)

Fontes: README do pgvector 0.8.7 e a execução dos scripts de `demo/parte-b/` em 08/12/2026 (pgvector 0.8.7 no
PostgreSQL 18.7, em Docker). Saídas completas em `demo/parte-b/saidas/`. Dados: os 142 artigos do RGCG da UFG
(os mesmos do RAG da parte A), quebrados também em 584 parágrafos, e embeddings `multilingual-e5-small`
(384 dimensões, distância de cosseno).

O enunciado cita quatro funcionalidades: junções, consultas com múltiplos vetores, consultas híbridas e
atualização de vetores. No pgvector todas são **SQL comum**, porque o vetor é só mais uma coluna. Essa é a
grande diferença para os bancos especializados, que implementam cada uma como recurso próprio, quando
implementam.

| Funcionalidade | pgvector | SGBD vetorial especializado (típico) |
|---|---|---|
| Junções | `JOIN`, `LATERAL`, chaves estrangeiras | em geral não há; a aplicação junta |
| Múltiplos vetores | várias colunas, tabela filha, agregação; sem recurso pronto | recurso pronto em alguns (Milvus, Qdrant, Vespa) |
| Consulta híbrida | `WHERE` com todo o SQL, busca textual, índice parcial | filtro de metadados com linguagem própria |
| Atualização | `UPDATE` transacional, visível no `COMMIT` | `upsert`; às vezes visível só após um *refresh* |

## Esquema usado na demonstração

```text
capitulos (capitulo PK, ordem, titulo, embedding_titulo vector(384))   12 linhas
    ^ FK
trechos   (id PK, capitulo FK, artigo, pagina, texto, embedding vector(384), busca tsvector)   142
    ^ FK ON DELETE CASCADE
paragrafos (id PK, trecho_id FK, ordem, texto, embedding vector(384))   584
perguntas  (id PK, texto, embedding vector(384))   9 perguntas já convertidas em vetor
```

A tabela `perguntas` guarda o vetor de cada pergunta de exemplo; assim os scripts SQL rodam direto no psql,
pegando o vetor da consulta por subconsulta. Índices: HNSW em `trechos.embedding` e `paragrafos.embedding`,
B-tree em `capitulo`, GIN em `busca`.

## 1. Junções (`sql/02_juncoes.sql`)

**Junção relacional + similaridade.** O vetor participa do `JOIN` como qualquer coluna:

```sql
SELECT t.artigo, c.capitulo, c.titulo, t.embedding <=> p.embedding AS distancia
FROM trechos t
JOIN capitulos c ON c.capitulo = t.capitulo
JOIN perguntas p ON p.id = 'frequencia'
ORDER BY t.embedding <=> p.embedding LIMIT 5;
-- Arts. 87, 89, 88 (Capítulo IV, "Da Avaliação..."), 54, 115
```

**Junção de vizinhos mais próximos (kNN join) com `LATERAL`.** Para cada pergunta, os 2 artigos mais próximos.
O `LATERAL` executa a subconsulta uma vez por linha de fora, e cada execução é um `ORDER BY ... LIMIT` que o
HNSW sabe responder. Plano com o índice: `Nested Loop -> Limit -> Index Scan using trechos_embedding_idx,
Order By: (embedding <=> p.embedding)`. Com 142 linhas o otimizador prefere `Seq Scan + Sort`, que custa menos.

**Junção por similaridade (theta-join com distância).** Pares de artigos quase iguais:

```sql
SELECT a.artigo, b.artigo, a.embedding <=> b.embedding AS d
FROM trechos a JOIN trechos b ON a.id < b.id AND a.embedding <=> b.embedding < 0.06;
-- 19 pares; o mais próximo: Arts. 70 e 71 (0.013), redações quase idênticas
```

Aqui aparece o contraste com o relacional: **nenhum algoritmo de junção visto em sala ajuda**. O *hash join* e
o *merge join* precisam de igualdade; a B-tree, de ordem total; o HNSW só responde "os k mais próximos". O
plano é um laço aninhado que calcula a distância para ~n²/2 pares (`Rows Removed by Filter: 70` por linha
externa, 142 laços). A reescrita com `LATERAL ... ORDER BY distância LIMIT 3` usa o HNSW e achou os mesmos 19
pares, mas em geral é aproximada: o índice pode perder vizinhos, e o `k` limita quantos pares cada artigo
forma.

**Agregação + junção: centróide de cada capítulo.** `avg(embedding) GROUP BY capitulo` dá o "centro" do
capítulo, e comparar a pergunta com os 12 centros sugere em que capítulo procurar (a mesma ideia do IVFFlat).
É um palpite grosseiro: para "nota mínima" o centro mais próximo foi o do Capítulo III, mas a resposta está no
IV.

**Integridade referencial.** Inserir um artigo de um capítulo inexistente falha com
`violates foreign key constraint "trechos_capitulo_fkey"`. Num banco especializado, o *payload* é JSON livre e
não há essa verificação.

## 2. Consultas com múltiplos vetores (`sql/03_multivetor.sql`)

O pgvector não tem um recurso "multi-vector" pronto. Cada caso vira SQL comum, mas com uma limitação
arquitetural: **o índice só acelera um `ORDER BY distância LIMIT k` por vez**. Uma ordenação por uma
combinação de distâncias não usa índice nenhum (plano: `Seq Scan + Sort`, exato). Para tabelas grandes, o
padrão é **gerar candidatos pelo índice e reordenar** numa CTE, o que é aproximado.

**(A) Vários vetores na consulta** ("nota mínima" e "frequência mínima" juntas):

| Estratégia | SQL | Usa índice? | Top 3 |
|---|---|---|---|
| média dos vetores | `ORDER BY embedding <=> (SELECT avg(embedding) FROM perguntas WHERE ...)` | sim | 82, 107, 54 |
| soma das distâncias ("E") | `ORDER BY (e <=> n) + (e <=> f)` | não (Seq Scan + Sort) | 82, 107, 54 |
| RRF dos dois rankings ("OU") | um kNN por pergunta (`LATERAL`) + `UNION`/`GROUP BY` + `sum(1/(60+pos))` | sim, um por pergunta | 107, 87, 82 |

**(B) Vários vetores por linha.** Cada artigo tem o próprio vetor e herda o vetor do título do capítulo
(`capitulos.embedding_titulo`). Score = 0,5 x d(artigo) + 0,5 x d(título). Para "Posso cancelar uma disciplina
porque comecei um estágio?", os Arts. 28 e 29 (sobre estágio, Capítulo I) saem do topo e sobem os do Capítulo
III, cujo título fala em "Cancelamento". Mas o Art. 115 (exclusão) também sobe, para o 1º lugar: o peso é um
parâmetro a calibrar, não uma melhora garantida. A versão "candidatos + reordenação" (30 pelo HNSW) deu o
mesmo resultado.

**(C) Vários vetores por documento** (tabela `paragrafos`, um vetor por parágrafo ou inciso). O artigo vale
pelo seu parágrafo mais próximo (*MaxSim*): `DISTINCT ON (trecho_id) ... ORDER BY distância`, ou `GROUP BY` +
`min()`.

"Quantas vezes posso reprovar na mesma disciplina?"

| Posição | Um vetor por artigo | Melhor parágrafo do artigo |
|---|---|---|
| 1 | Art. 107 | Art. 107 |
| 2 | Art. 115 | Art. 64, inciso I ("ter sido reprovado com nota final igual ou maior a 5,0...") |
| 3 | Art. 89 (revisão de frequência) | Art. 115, inciso IV ("for reprovado por média e falta...") |
| 4 | Art. 85 (revisão de nota) | Art. 71, inciso I ("ter sido reprovado no componente curricular...") |

Artigos longos misturam assuntos, e o vetor único "dilui" o inciso que interessa. Com um vetor por parágrafo,
os incisos sobre reprovação entram no lugar das revisões. Para "Gestante tem direito a tratamento
excepcional?", a versão com o índice (20 parágrafos candidatos agrupados por artigo) devolve o Art. 117 e, de
quebra, o parágrafo exato (§ 5º, sobre gestante), um contexto menor e mais preciso para mandar ao LLM.

**Interação tardia (estilo ColBERT).** Várias perguntas contra vários parágrafos:
score = soma, para cada pergunta, da menor distância a um parágrafo do artigo. É um `GROUP BY trecho, pergunta`
seguido de outro `GROUP BY trecho`. Melhores: Art. 107 (0,277) e Art. 64 (0,290).

## 3. Consultas híbridas (`sql/04_hibrida.sql`)

**Filtro é `WHERE`.** Igualdade, intervalo, `NOT BETWEEN`, filtro numa tabela juntada (`c.ordem BETWEEN 2 AND
4`): qualquer predicado SQL. O otimizador escolhe o caminho pelo custo. Com `capitulo = 'Capítulo IV'` (27 de
142 linhas), ele usa a **B-tree** do capítulo e ordena só essas linhas pela distância (resultado exato),
ignorando o HNSW.

**Texto + vetor.** A busca textual do próprio PostgreSQL (`tsvector` gerado, índice GIN, dicionário
`portuguese`) junto com a semântica:

| Pergunta: segunda chamada | Resultado |
|---|---|
| só texto: `plainto_tsquery('segunda chamada')` | Arts. 84 e 83 |
| só texto, com "doença" | 0 artigos: a busca textual é booleana e não entende sinônimos |
| texto filtra (`@@ 'chamada'`), vetor ordena | 84, 83, 116 |
| fusão RRF (top 20 do texto com OU + top 20 do vetor) | 84 e 83 em 1º e 2º nos dois rankings; depois 35, 76, 36 |

**O filtro depois do índice**, em pequena escala (a parte A mede em 50 mil vetores). Filtro em `paragrafos`:
só os "Parágrafo único" (29 de 584, 5%), sem índice. O vetor da consulta vem de uma subconsulta escalar
(`InitPlan`), que o HNSW usa como constante.

| Configuração | Pediu | Recebeu |
|---|---|---|
| exata (sem índice vetorial) | 5 | 5 |
| HNSW, `ef_search = 10` | 5 | **2** (`Rows Removed by Filter: 8`) |
| HNSW + `hnsw.iterative_scan = relaxed_order` | 5 | 5 |

Num relacional, `LIMIT 5` com filtro sempre devolve 5 se houver 5. Com índice aproximado, o filtro é aplicado
aos candidatos que o índice entregou.

**Índice parcial.** `CREATE INDEX ... USING hnsw (embedding vector_cosine_ops) WHERE capitulo = 'Capítulo IV'`
(64 kB, contra 296 kB do índice completo). No plano não aparece `Filter`: tudo o que esse índice entrega já
satisfaz o `WHERE`, então o problema anterior some. Para mostrá-lo em uso, a demo apaga a B-tree do capítulo
**dentro de uma transação** e desfaz com `ROLLBACK`: no PostgreSQL até o DDL é transacional.

## 4. Atualização de vetores (`atualizar.py`)

Em Python porque, quando o texto muda, o embedding tem de ser recalculado pelo modelo, que roda na aplicação.
O SGBD garante que texto, vetor e parágrafos mudem juntos.

1. **Emenda (fictícia) do Art. 73** ("4 semestres" passa a "2"): `UPDATE` do texto e do vetor em `trechos`,
   `DELETE`/`INSERT` dos vetores em `paragrafos`, numa transação só. Outra sessão, durante a transação, ainda
   lê o texto antigo e os 3 parágrafos antigos (**MVCC**). Logo depois do `COMMIT`, a busca já reflete o vetor
   novo (o Art. 73, que estava em 2º com 0,129, sai do top 3 e o Art. 60 entra em 3º com 0,136), **sem reconstruir o índice nem esperar
   *refresh***. Em alguns bancos de busca o dado novo só fica visível após um intervalo de atualização.
2. **Inserir e apagar.** Um Art. 133 fictício (trancamento para atletas) aparece em 1º (0,093) para a pergunta
   do atleta no instante do `COMMIT`; com o `DELETE` some da busca, e seus parágrafos somem por
   `ON DELETE CASCADE`.
3. **Atomicidade.** `UPDATE` do vetor seguido de um `INSERT` que viola a chave estrangeira: o `ROLLBACK`
   desfaz também a troca do vetor.
4. **Custo físico** (cópia de `paragrafos`, 582 linhas, `fillfactor = 50`, índice HNSW de 1.176 kB):

| UPDATE de todas as linhas | Tempo | WAL | HOT | Índice HNSW depois |
|---|---|---|---|---|
| só a coluna `ordem` (sem índice) | 3 ms | 44 kB | 582 de 582 | 1.176 kB |
| vetor com o mesmo valor | 15 ms | 44 kB | 582 de 582 | 1.176 kB |
| vetor alterado (1ª vez) | 525 ms | 2.764 kB | 0 de 582 | 2.336 kB |
| vetor alterado (2ª vez) | 539 ms | 2.754 kB | 0 de 582 | 3.496 kB |
| vetor alterado (3ª vez) | 543 ms | 2.743 kB | 0 de 582 | 4.656 kB |

Depois: `VACUUM` (0,8 s, 1.746 tuplas mortas) não diminui o índice (4.656 kB; o espaço é reaproveitado, não
devolvido); `REINDEX` volta a 1.176 kB.

Como ler, com o que se viu em sala:

- **MVCC:** o `UPDATE` cria uma nova versão da linha. Se nenhuma coluna indexada muda e há espaço na página, é
  um **HOT update**: nenhum índice é tocado (3 ms, 44 kB de WAL). O PostgreSQL compara o valor binário, então
  até `SET embedding = embedding` é HOT.
- **Vetor alterado = nova entrada no HNSW**, que é **inserida no grafo**: busca os vizinhos, liga a nova entrada
  e altera as páginas deles (mais de 100 vezes mais lento e 60 vezes mais WAL do que o HOT; os tempos variam um pouco a cada rodada). A entrada antiga
  continua no índice até o `VACUUM`, então o índice cresce 1.160 kB a cada rodada: atualizar um vetor custa
  como um `DELETE` + `INSERT` no índice.
- Por isso, em cargas com muitas atualizações de vetor, a documentação recomenda `REINDEX INDEX CONCURRENTLY`
  periódico, e o *fillfactor* menor ajuda as atualizações que não tocam o vetor.

## Perguntas que podem cair

- **O pgvector faz junção?** Sim, qualquer junção do SQL. O que não existe é um algoritmo de junção acelerado
  por índice para "distância < limiar"; o caminho é `LATERAL` + kNN (aproximado) ou laço aninhado (exato, n²).
- **Tem multi-vector?** Não como recurso pronto. Faz-se com várias colunas (soma ponderada), tabela filha
  (MaxSim com `GROUP BY` + `min`) ou várias consultas fundidas (RRF). Só uma ordenação por vez usa o índice.
- **Como é a consulta híbrida?** `WHERE` comum. Cuidado com índice aproximado + filtro seletivo: usar busca
  iterativa, B-tree no filtro ou índice parcial.
- **E a busca por palavra-chave?** O PostgreSQL já tem (`tsvector`, GIN). Fusão com RRF em SQL.
- **Atualizar um vetor é caro?** Mais do que atualizar uma coluna comum: não é HOT, gera ~60 vezes mais WAL e
  deixa entradas mortas no índice até o `VACUUM`/`REINDEX`. Em troca, a mudança é transacional e visível no
  `COMMIT`.
