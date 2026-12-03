# Atividade extra: integração do pgvector com um LLM (Pessoa A)

Código em `demo/parte-a/rag/`. Um RAG (*retrieval-augmented generation*) simples sobre o Regulamento Geral
dos Cursos de Graduação da UFG (RGCG, Resolução CEPEC nº 1791/2022, documento público), um trecho por
artigo (142 trechos). Escolhemos o RGCG porque o LLM não o conhece de cor: a diferença entre responder com
e sem o banco aparece na hora.

## Como funciona (4 passos)

1. **Embeddings dos documentos** (`rag/carregar.py`): o modelo `multilingual-e5-small` (ONNX, roda na CPU,
   grátis) transforma cada artigo num vetor de 384 dimensões, com norma 1. Medido: 27,5 s para os 142.
2. **Guardar no SGBD**: tabela `trechos` com o vetor **ao lado** de atributos comuns (capítulo, artigo,
   página, texto), carregada com `COPY` binário. Dois índices na mesma tabela: HNSW no vetor
   (`vector_cosine_ops`) e B-tree no capítulo.
3. **Busca por similaridade** (`rag/perguntar.py`): a pergunta vira vetor e o SQL traz os 4 artigos mais
   próximos pela distância de cosseno; opcionalmente com filtro relacional (consulta híbrida):

   ```sql
   SELECT capitulo, artigo, pagina, texto, embedding <=> :q AS distancia
   FROM trechos
   WHERE capitulo = 'Capítulo IV'          -- opcional: filtro em atributo comum
   ORDER BY embedding <=> :q
   LIMIT 4;
   ```

4. **Contexto para o LLM**: os 4 trechos vão no prompt do `openai/gpt-oss-20b` (Groq, plano gratuito),
   com a instrução de usar só os trechos e citar o artigo.

## O que a demonstração mostra (rodado em 03/12/2026)

| Pergunta | Sem o banco (LLM sozinho) | Com RAG no pgvector |
|---|---|---|
| Quantas vezes posso trancar o curso? | "até três vezes consecutivas... limite total de seis" (**inventado**) | "até 4 semestres letivos, consecutivos ou alternados (Art. 73)" (**certo**) |
| Qual a nota mínima para ser aprovado? (filtro `Capítulo IV`) | - | "6,0 (seis), conforme Art. 82, § 3º" |

Tempos: busca no pgvector ~3 ms; embedding da pergunta ~1,5 s (a maior parte é carregar o modelo);
LLM ~1 s.

## Onde o SGBD entra (o ponto para a disciplina)

- O banco guarda o vetor e os metadados **na mesma linha e na mesma transação**: não há um segundo sistema
  (um banco relacional para o texto e outro para os vetores) para manter sincronizado.
- A recuperação é **SQL**: o filtro por capítulo é um `WHERE` comum, e dá para juntar com outras tabelas.
- O planejador escolhe o caminho pelo custo (planos em `demo/parte-a/rag/planos.txt`): com 142 linhas ele
  prefere ler a tabela e ordenar (exato); com o filtro, usa a B-tree do capítulo e ordena só as 27 linhas
  dele; o HNSW só aparece forçando (`enable_seqscan = off`). Com milhares de documentos, o HNSW passa a
  compensar (ver as medições de arquitetura).

## Limites (para não exagerar na apresentação)

- 142 trechos e duas perguntas de exemplo: é uma demonstração, não uma avaliação de qualidade.
- O LLM pode errar mesmo com o contexto certo; o prompt pede para dizer quando os trechos não respondem.
- Usa a API grátis do Groq (cada pessoa cria a própria chave em console.groq.com; a chave vai num `.env`
  que o git ignora).

## Perguntas que podem cair

- **O que é um embedding?** Um vetor que representa o significado do texto; textos parecidos ficam perto.
- **Por que cosseno?** O E5 foi treinado para comparar por cosseno; com vetores de norma 1, cosseno e
  produto interno dão a mesma ordem.
- **Por que não mandar o regulamento inteiro para o LLM?** Custo e limite de contexto; e a busca escolhe os
  4 artigos relevantes em milissegundos.
- **Onde está o "banco vetorial" nisso?** Nos passos 2 e 3: guardar e buscar por similaridade, com índice
  e filtro, dentro do PostgreSQL.
