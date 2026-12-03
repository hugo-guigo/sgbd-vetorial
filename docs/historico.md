# Breve histórico do pgvector (Pessoa A)

Fontes: repositório oficial (github.com/pgvector/pgvector), CHANGELOG.md e o código das versões citadas,
conferidos em 03/12/2026.

## O que é

O pgvector é uma **extensão** do PostgreSQL, não um SGBD separado. Ele acrescenta ao Postgres:

- tipos de dado para vetores (`vector`, e desde a 0.7.0 `halfvec`, `sparsevec` e índices sobre `bit`);
- operadores de distância (`<->` L2, `<#>` produto interno negativo, `<=>` cosseno, `<+>` L1);
- dois métodos de acesso de índice para busca aproximada de vizinhos: IVFFlat e HNSW.

Todo o resto (armazenamento, transações, WAL, replicação, planejador, SQL, JOIN) é o próprio PostgreSQL.
Essa é a diferença principal para SGBDs vetoriais especializados como Qdrant, Milvus ou Chroma, que
implementam o próprio armazenamento e a própria API.

## Linha do tempo

| Versão | Data | O que mudou |
|---|---|---|
| 0.1.0 | 20/04/2021 | Primeira versão: tipo `vector`, distâncias L2, produto interno e cosseno, índice IVFFlat |
| 0.4.0 | 11/01/2023 | Vetor de até 16.000 dimensões (antes 1.024); índice até 2.000 |
| 0.5.0 | 28/08/2023 | Índice **HNSW**; construção paralela do IVFFlat |
| 0.6.0 | 29/01/2024 | Construção paralela do HNSW; menos WAL na construção |
| 0.7.0 | 29/04/2024 | Tipos `halfvec` (meia precisão) e `sparsevec` (esparso); índice em `bit`; quantização binária |
| 0.8.0 | 30/10/2024 | **Busca iterativa no índice** (resolve o filtro depois do índice, ver arquitetura) |
| 0.8.1 | 04/09/2025 | Suporte ao PostgreSQL 18 |
| **0.8.7** | **01/10/2026** | **Versão atual** (correção de estouro de buffer na construção do IVFFlat) |
| 0.9.0 | em desenvolvimento | I/O assíncrono nos índices; deixa de suportar PostgreSQL 13 e 14 |

## Quem desenvolve

- Criado por **Andrew Kane** (GitHub `ankane`), que é de longe o maior contribuidor (mais de 2 mil
  commits). O projeto fica na organização `pgvector` no GitHub, com contribuições da comunidade.
- Licença no estilo da licença do PostgreSQL (permissiva, open source).
- Cerca de 24 mil estrelas no GitHub em dez/2026.
- Há bibliotecas cliente para muitas linguagens (Python, Java, Go, Ruby, Node, C#...), porque qualquer
  driver do Postgres já fala com ele: o vetor é só mais um tipo.

## Contraste com o relacional

O ponto do histórico que mais importa para a apresentação: o pgvector **nasceu dentro de um SGBD
relacional**. Ele usa a extensibilidade que o PostgreSQL oferece desde os anos 1990 (tipos, operadores e
métodos de acesso de índice definidos pelo usuário) em vez de reescrever um banco.

## Perguntas que podem cair

- **O pgvector é um SGBD vetorial?** É uma extensão que torna o PostgreSQL um SGBD com suporte a vetores.
  O enunciado aceita explicitamente essa opção.
- **Por que não um banco especializado?** Os vetores ficam junto dos dados relacionais (mesma transação,
  mesmo backup, JOIN, filtros em SQL). O custo é não ter uma arquitetura pensada só para vetores
  (por exemplo, distribuição nativa entre máquinas).
- **Qual a versão atual?** 0.8.7, de 01/10/2026. A demo usa a imagem oficial `pgvector/pgvector:0.8.7-pg18`
  (PostgreSQL 18.7).
