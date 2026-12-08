# Estudo e avaliação de um SGBD vetorial

Atividade supervisionada de Sistemas Gerenciadores de Banco de Dados (Ciência da Computação, UFG, 2º semestre de 2026, Prof. Leonardo Andrade Ribeiro).

O grupo apresenta e demonstra um SGBD vetorial, sempre em contraste com o SGBD relacional visto em sala.

- **SGBD escolhido:** [pgvector](https://github.com/pgvector/pgvector) 0.8.7, extensão do PostgreSQL (a demo usa o PostgreSQL 18.7).
- **Grupo (3 a 5 pessoas):** a preencher.

## O que a apresentação precisa ter

| Seção | Conteúdo | Responsável |
|---|---|---|
| Breve histórico | lançamento, quem desenvolve, versão atual | Hugo (parte A): `docs/historico.md` |
| API | carga de dados, linguagem de consulta e modificação | Nicole (parte B): `docs/api.md`, `demo/parte-b/sql/01_api.sql` |
| Funcionalidades | junções, consultas com múltiplos vetores, consultas híbridas (filtro em atributos não vetoriais), atualização de vetores | Nicole (parte B): `docs/funcionalidades.md`, `demo/parte-b/` |
| Arquitetura | armazenamento, índices, processamento de consultas, transações; contraste com o relacional | Hugo (parte A): `docs/arquitetura.md`, `demo/parte-a/arquitetura/` |
| Metodologia | como o grupo se organizou: reuniões, divisão de tarefas, execução | esqueleto em `docs/metodologia.md` (a completar pelo grupo) |
| Demonstração | mostra a API, as funcionalidades e a arquitetura apresentadas | roteiro em `docs/demonstracao.md`; código em `demo/parte-a/` e `demo/parte-b/` |
| Atividade extra (o grupo vai fazer) | integração do SGBD com um LLM, na apresentação e na demonstração | Hugo (parte A): `docs/atividade-extra-llm.md`, `demo/parte-a/rag/` |

Avaliação: clareza, corretude e profundidade (destaque para o contraste com o relacional), qualidade da demonstração, presença e participação nas outras apresentações. A nota é individual e qualquer integrante pode ser perguntado sobre qualquer parte.

## Entrega

- Apresentação na data do Plano de Curso: a preencher.
- Slides em PDF na tarefa da Plataforma Turing.

## Estrutura do repositório

```text
demo/     código e dados da demonstração
docs/     anotações de estudo por seção (histórico, API, arquitetura...)
slides/   fonte e PDF final dos slides
```

## Como contribuir

1. Clone o repositório e crie uma branch para a sua parte: `git checkout -b nome/secao`.
2. Faça commits pequenos e abra um pull request para a `main`.
3. Não suba senhas, chaves de API nem arquivos `.env` (já estão no `.gitignore`).
