# Busca vetorial no PostgreSQL com pgvector

Atividade supervisionada de Sistemas Gerenciadores de Banco de Dados (Ciência da Computação, UFG, 2º semestre de 2026, Prof. Leonardo Andrade Ribeiro).

O grupo apresenta e demonstra um SGBD vetorial, sempre em contraste com o SGBD relacional visto em sala.

- **SGBD escolhido:** [pgvector](https://github.com/pgvector/pgvector) 0.8.7, extensão do PostgreSQL (a demo usa o PostgreSQL 18.7).
- **Apresentação:** 09/12/2026, às 11h.

## Grupo

| Integrante | GitHub |
|---|---|
| Ana Júlia Lima Tolêdo | [ana-toledo](https://github.com/ana-toledo) |
| Hugo Guilherme de Assis Paula | [hugo-guigo](https://github.com/hugo-guigo) |
| Nicole Cabral Lopes Dantas | [nicolecab](https://github.com/nicolecab) |
| Rafael Alves Padilha | [RafaVisten](https://github.com/RafaVisten) |

## Seções da apresentação

Na ordem do sumário dos slides. "Estudo e demo" é quem escreveu as anotações e o código do repositório; "Slides" é quem montou a seção no deck.

| Seção | Conteúdo | Estudo e demo | Slides |
|---|---|---|---|
| Histórico | lançamento, quem desenvolve, versão atual | Hugo: `docs/historico.md` | Ana |
| Principais funcionalidades | junções, consultas com múltiplos vetores, consultas híbridas (filtro em atributos não vetoriais), atualização de vetores | Nicole: `docs/funcionalidades.md`, `demo/parte-b/` | Ana |
| Arquitetura | armazenamento, índices, processamento de consultas, transações; contraste com o relacional | Hugo: `docs/arquitetura.md`, `demo/parte-a/arquitetura/` | Rafael |
| API | carga de dados, linguagem de consulta e modificação | Nicole: `docs/api.md`, `demo/parte-b/sql/01_api.sql` | Rafael |
| Integração com LLM (atividade extra) | RAG simples: embeddings no pgvector, busca por similaridade em SQL e resposta de um LLM | Hugo: `docs/atividade-extra-llm.md`, `demo/parte-a/rag/` | Hugo |
| Metodologia de trabalho | reuniões, divisão de tarefas, execução | `docs/metodologia.md` | grupo |
| Demonstração | API, funcionalidades, arquitetura e LLM, ao vivo | Nicole: roteiro em `docs/demonstracao.md`; código em `demo/parte-a/` e `demo/parte-b/` | - |

Avaliação: clareza, corretude e profundidade (destaque para o contraste com o relacional), qualidade da demonstração, presença e participação nas outras apresentações. A nota é individual e qualquer integrante pode ser perguntado sobre qualquer parte.

## Como rodar a demonstração

Tudo roda local e de graça (Docker, Python e a API gratuita do Groq para o LLM). O passo a passo está em
`docs/demonstracao.md`; os detalhes de cada parte, em `demo/parte-a/README.md` e `demo/parte-b/README.md`.

## Entrega

- Apresentação em 09/12/2026, às 11h, com demonstração ao vivo.
- Slides em PDF na tarefa da Plataforma Turing; uma cópia do PDF final fica em `slides/`.

## Estrutura do repositório

```text
demo/     código e dados da demonstração (parte-a: banco, arquitetura e LLM; parte-b: API e funcionalidades)
docs/     anotações de estudo por seção e roteiro da demonstração
slides/   PDF final da apresentação
```

## Como contribuir

1. Clone o repositório e crie uma branch para a sua parte: `git checkout -b nome/secao`.
2. Faça commits pequenos e abra um pull request para a `main`.
3. Não suba senhas, chaves de API nem arquivos `.env` (já estão no `.gitignore`).
