# Metodologia de trabalho

> **Esqueleto.** O enunciado pede "como o grupo organizou e desenvolveu suas atividades, incluindo a dinâmica
> das reuniões (presenciais, virtuais, grupo de WhatsApp, etc.), a distribuição das responsabilidades e a
> execução das tarefas". O que está abaixo veio do histórico do repositório; o que só o grupo sabe está marcado
> **[A PREENCHER]**. Apague este aviso quando completar.

## Integrantes e responsabilidades

| Integrante | Responsabilidade | Entregas no repositório |
|---|---|---|
| Hugo Guilherme | Parte A: histórico, aspectos arquiteturais e atividade extra (integração com LLM) | `docs/historico.md`, `docs/arquitetura.md`, `docs/atividade-extra-llm.md`, `demo/parte-a/`, `slides/parte-a.*` |
| Nicole | Parte B: API, funcionalidades, metodologia e roteiro da demonstração | `docs/api.md`, `docs/funcionalidades.md`, `docs/metodologia.md`, `docs/demonstracao.md`, `demo/parte-b/` |
| [A PREENCHER] | [A PREENCHER] | |
| [A PREENCHER] | [A PREENCHER] | |

O grupo tem de 3 a 5 pessoas; a nota é individual e qualquer integrante pode ser perguntado sobre qualquer
parte. Por isso: [A PREENCHER: como o grupo garantiu que todos dominassem tudo, por exemplo um ensaio geral
em que cada um apresenta a parte de outro].

## Escolha do SGBD

- **pgvector** (extensão do PostgreSQL), opção aceita explicitamente pelo enunciado.
- Motivo técnico: permite o contraste mais direto com o relacional visto em sala, porque armazenamento,
  transações e otimizador são os do PostgreSQL, e só o tipo, os operadores e os índices são novos.
- [A PREENCHER: como e quando o grupo decidiu; outros sistemas considerados (Qdrant, Milvus, Chroma...)].

## Dinâmica das reuniões e comunicação

- [A PREENCHER: reuniões presenciais e/ou virtuais (ferramenta), frequência, duração].
- [A PREENCHER: grupo de WhatsApp: para que foi usado (avisos, dúvidas rápidas, divisão de tarefas)].
- [A PREENCHER: datas das reuniões principais e o que foi decidido em cada uma].

## Organização do trabalho

- **Repositório no GitHub** (`hugo-guigo/sgbd-vetorial`) com uma pasta por tipo de entrega (`docs/`, `demo/`,
  `slides/`) e um arquivo de anotações por seção da apresentação.
- **Fluxo com branches e pull requests:** cada pessoa trabalha numa branch (`nome/secao`) e abre um PR para a
  `main`. A estrutura inicial e a Parte A entraram em 03/12/2026 (PR #1); a Parte B, em 08/12/2026.
- **Divisão por seção do enunciado:** a Parte A cobriu teoria e arquitetura; a Parte B, a API e as
  funcionalidades pedidas (junções, múltiplos vetores, consultas híbridas, atualizações).
- **Ambiente reproduzível:** um único `docker-compose.yml` (pgvector 0.8.7 no PostgreSQL 18.7) e dependências
  com versão fixa, para que todos rodem a mesma demonstração e obtenham os mesmos números.
- **Evidência antes de afirmação:** cada afirmação dos slides sobre desempenho ou comportamento vem de um script
  que roda no banco (`medir.py`, scripts SQL da parte B, `atualizar.py`), com a saída guardada no repositório.
- **Uso de assistentes de IA:** [A PREENCHER: se e como o grupo usou (por exemplo, o Claude para revisar
  código e texto), e como os resultados foram conferidos].

## Cronograma

| Data | Atividade |
|---|---|
| [A PREENCHER] | Formação do grupo e escolha do SGBD |
| 03/12/2026 | Estrutura do repositório; Parte A (histórico, arquitetura, RAG) e slides da Parte A |
| 08/12/2026 | Parte B (API, funcionalidades, roteiro da demonstração) |
| [A PREENCHER] | Slides finais unificados e ensaio |
| [A PREENCHER] | Apresentação (data do Plano de Curso) e envio do PDF na Plataforma Turing |

## Dificuldades e como foram resolvidas

- [A PREENCHER: dificuldades de organização, se houve].
- Técnicas registradas no repositório: o padrão de memória compartilhada do Docker (64 MB) não bastava para
  construir o HNSW de 50 mil vetores em paralelo (resolvido com `shm_size: 512mb`); em tabelas pequenas o
  otimizador ignora o índice vetorial, então as demos mostram o plano escolhido e o plano forçado
  (`enable_seqscan = off`).

## Resumo para um slide

- Divisão por seção do enunciado (Parte A: teoria e arquitetura; Parte B: API e funcionalidades).
- [A PREENCHER: reuniões e comunicação, numa linha].
- GitHub com branches e pull requests; Docker para todos rodarem a mesma demo.
- Toda afirmação dos slides tem um script que a reproduz.
