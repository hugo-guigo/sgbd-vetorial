# Metodologia de trabalho

O enunciado pede "como o grupo organizou e desenvolveu suas atividades, incluindo a dinâmica das reuniões
(presenciais, virtuais, grupo de WhatsApp, etc.), a distribuição das responsabilidades e a execução das tarefas".

## Integrantes e responsabilidades

| Integrante | Responsabilidade | Entregas |
|---|---|---|
| Ana Júlia Lima Tolêdo | Formatação da apresentação e seções Histórico e Principais Funcionalidades nos slides | slides |
| Hugo Guilherme de Assis Paula | Parte A: estudo do histórico e da arquitetura, e a integração com LLM (atividade extra) | `docs/historico.md`, `docs/arquitetura.md`, `docs/atividade-extra-llm.md`, `demo/parte-a/`, slides da integração com LLM |
| Nicole Cabral Lopes Dantas | Parte B: API, funcionalidades e roteiro da demonstração | `docs/api.md`, `docs/funcionalidades.md`, `docs/metodologia.md`, `docs/demonstracao.md`, `demo/parte-b/` |
| Rafael Alves Padilha | Seções Arquitetura e API nos slides | slides |

A nota é individual e qualquer integrante pode ser perguntado sobre qualquer parte; as anotações em `docs/`
terminam com as perguntas prováveis de cada seção, para todos estudarem.

## Escolha do SGBD

- **pgvector** (extensão do PostgreSQL), opção aceita explicitamente pelo enunciado.
- Motivo da escolha: familiaridade do grupo com o PostgreSQL.
- Vantagem para o trabalho: permite o contraste mais direto com o relacional visto em sala, porque
  armazenamento, transações e otimizador são os do PostgreSQL, e só o tipo, os operadores e os índices são novos.

## Comunicação

- Só um **grupo de WhatsApp**, usado para dividir as tarefas, dar avisos e tirar dúvidas e pedir correções.
- Os slides foram montados num deck compartilhado; o estudo e o código da demonstração, no repositório.

## Organização do trabalho

- **Repositório no GitHub** (`hugo-guigo/sgbd-vetorial`) com uma pasta por tipo de entrega (`docs/`, `demo/`,
  `slides/`) e um arquivo de anotações por seção da apresentação.
- **Fluxo com branches e pull requests:** cada pessoa trabalha numa branch (`nome/secao`) e abre um PR para a
  `main`. A estrutura inicial e a Parte A entraram em 03/12/2026 (PR #1); a Parte B, em 08/12/2026 (PR #2).
- **Divisão por seção do enunciado:** a Parte A cobriu histórico, arquitetura e a integração com LLM; a Parte B,
  a API e as funcionalidades pedidas (junções, múltiplos vetores, consultas híbridas, atualizações); Ana Júlia e
  Rafael transformaram o estudo nos slides.
- **Ambiente reproduzível:** um único `docker-compose.yml` (pgvector 0.8.7 no PostgreSQL 18.7) e dependências
  com versão fixa, para que todos rodem a mesma demonstração e obtenham os mesmos números.
- **Medições com script:** os números de desempenho e comportamento das anotações vêm de scripts que rodam no
  banco (`medir.py`, scripts SQL da parte B, `atualizar.py`), com a saída guardada no repositório.
- **Uso de IA:** só o Hugo usou, com o Claude Code (Anthropic), para escrever e revisar o código e as anotações
  da Parte A a partir de especificações curtas, revisando cada etapa antes de juntar ao repositório. Os
  resultados foram conferidos rodando os scripts no banco.

## Cronograma

| Data | Atividade |
|---|---|
| 03/12/2026 | Estrutura do repositório; Parte A (histórico, arquitetura e integração com LLM) |
| 08/12/2026 | Parte B (API, funcionalidades e roteiro da demonstração); slides finalizados |
| 09/12/2026 | Apresentação às 11h, com demonstração ao vivo; envio do PDF na Plataforma Turing |

## Dificuldades técnicas e como foram resolvidas

- O padrão de memória compartilhada do Docker (64 MB) não bastava para construir o HNSW de 50 mil vetores em
  paralelo (resolvido com `shm_size: 512mb`).
- Em tabelas pequenas o otimizador ignora o índice vetorial, então as demos mostram o plano escolhido e o plano
  forçado (`enable_seqscan = off`).

## Resumo para um slide

- Divisão por seção do enunciado: estudo e demo (Hugo e Nicole) e slides (Ana Júlia e Rafael).
- Comunicação só pelo grupo de WhatsApp: divisão de tarefas, avisos, dúvidas e correções.
- GitHub com branches e pull requests; Docker para todos rodarem a mesma demo.
