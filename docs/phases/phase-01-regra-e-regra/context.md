---
kind: phase
name: phase-01-regra-e-regra
sources_mtime:
  docs/project-plan.md: "2026-12-28T14:43:07+0100"
  docs/decisions/technical-decisions-regra-e-regra.md: "2026-12-28T16:55:10+0100"
---

# phase-01-regra-e-regra — Context

## Scope

**Phase name:** Regra é regra

**Capabilities** (literal, `docs/project-plan.md`):

- Dados do condomínio carregados de `dados/` sem alterar os arquivos, com mudanças persistidas e um comando que restaura reservas e visitantes ao estado inicial
- Exclusividade de uma reserva ativa por área e data garantida no instante da gravação, com recusa normal para quem perde a disputa e código de reserva que nunca se repete
- Tools de reservas e visitantes que usam o apartamento da sessão e nunca expõem dados de outro apartamento, nem ao informar que uma data está ocupada
- Agente principal que distribui o trabalho entre pelo menos dois especialistas
- Confirmação obrigatória para reserva com taxa e autorização de visitante, pendente até a resposta pela API, executada uma única vez quando aprovada e sem efeito quando negada
- API com as rotas de sessões, mensagens, confirmações, eventos e verificação, seguindo caminhos, campos, formatos e códigos de status do enunciado
- Regulamento consultado sob demanda, sem trechos de capítulos de outros assuntos nos eventos da sessão e sem o texto nas instruções do agente principal
- Conversas, eventos, confirmações pendentes e dados do condomínio preservados após o reinício da API
- Execução reproduzível a partir de um clone limpo, com versões fixadas, `.env.example`, fluxo do avaliador aprovado e README com Arquitetura, Garantias e Como rodar

**Out of scope:** interface visual, autenticação, pagamento e estorno, regras de antecedência, datas passadas, horários de uso e capacidade das áreas, duas respostas simultâneas para a mesma confirmação, comportamento para apartamento inexistente, tom e redação das respostas, evals e deploy. Testes automatizados não são exigidos pelo enunciado; aqui eles são escolha nossa, para provar as garantias.

**Deliverables:** os 15 passos do fluxo do avaliador conferidos com o Gemini real, aprovação concluída após reinício da API e README com os comandos conferidos em clone limpo.

**Affected subprojects:**

- `aurora` — no specific note

**Deferred subprojects:** _None._

**Sequencing notes:** "Entrega única, na ordem: dados e exclusividade, tools, agentes, confirmação, API, regulamento, reinício, fluxo do avaliador e README." O texto completo do enunciado está em `docs/ENUNCIADO.md`, que prevalece; os trechos que as capacidades resumem estão na tabela da Fase 01 em `docs/project-plan.md`. "A preservação de confirmações pendentes após o reinício é decisão deste plano, a partir da recomendação das dicas finais."

**Neighbors (for boundary detection only):**

- **Phase 00:** _No phase 00 defined._
- **Phase 02:** _No phase 02 defined._

## Decisions Index

| Ref | Source | Scope | Topic | Status | Decision | Libraries | Renders in | Capability |
|-----|--------|-------|-------|--------|----------|-----------|------------|------------|
| regra-e-regra/TD-01 | phase | Backend | Topologia dos agentes e acionamento dos especialistas | decided | A — `sub_agents` isolados | — | — | Agente principal que distribui o trabalho entre pelo menos dois especialistas |
| regra-e-regra/TD-02 | phase | Backend | Mecanismo de confirmação e retomada pela API | decided | A — confirmação nativa, sem `ResumabilityConfig` | — | — | Transversal — covers: "Confirmação obrigatória para reserva com taxa e autorização de visitante, pendente até a resposta pela API, executada uma única vez quando aprovada e sem efeito quando negada"; "API com as rotas de sessões, mensagens, confirmações, eventos e verificação, seguindo caminhos, campos, formatos e códigos de status do enunciado" |
| regra-e-regra/TD-03 | phase | Backend | Armazenamento dos dados do condomínio e das sessões | decided | A — SQLite em dois arquivos, sessões com `SqliteSessionService` | — | — | Transversal — covers: "Dados do condomínio carregados de `dados/` sem alterar os arquivos, com mudanças persistidas e um comando que restaura reservas e visitantes ao estado inicial"; "Conversas, eventos, confirmações pendentes e dados do condomínio preservados após o reinício da API" |
| regra-e-regra/TD-04 | phase | Backend | Exclusividade da reserva e código que nunca se repete | decided | A — índice único parcial, com cancelamento lógico | — | — | Exclusividade de uma reserva ativa por área e data garantida no instante da gravação, com recusa normal para quem perde a disputa e código de reserva que nunca se repete |
| regra-e-regra/TD-05 | phase | Backend | Consulta ao regulamento sem levar outros capítulos para os eventos | decided | A — especialista por `AgentTool`, com tool que lê um capítulo | — | — | Regulamento consultado sob demanda, sem trechos de capítulos de outros assuntos nos eventos da sessão e sem o texto nas instruções do agente principal |
| regra-e-regra/TD-06 | phase | Backend | Versão exata do ADK | decided | A — 2.17.1 | google-adk | — | Execução reproduzível a partir de um clone limpo, com versões fixadas, `.env.example`, fluxo do avaliador aprovado e README com Arquitetura, Garantias e Como rodar |
| regra-e-regra/TD-07 | phase | Backend | Modelo Gemini de cada agente | decided | A — misto: `gemini-3.8-flash` no principal, em `reservas` e em `visitantes`; `gemini-3.5-flash-lite` em `regulamento` | — | — | Transversal — covers: "Agente principal que distribui o trabalho entre pelo menos dois especialistas"; "Execução reproduzível a partir de um clone limpo, com versões fixadas, `.env.example`, fluxo do avaliador aprovado e README com Arquitetura, Garantias e Como rodar" |
| regra-e-regra/TD-08 | phase | Backend | Estratégia de testes | decided | A — duas camadas: `pytest` com modelo falso e script do fluxo real | pytest | — | Transversal — covers: "Confirmação obrigatória para reserva com taxa e autorização de visitante, pendente até a resposta pela API, executada uma única vez quando aprovada e sem efeito quando negada"; "Conversas, eventos, confirmações pendentes e dados do condomínio preservados após o reinício da API"; "Execução reproduzível a partir de um clone limpo, com versões fixadas, `.env.example`, fluxo do avaliador aprovado e README com Arquitetura, Garantias e Como rodar" |
| regra-e-regra/TD-09 | phase | Backend | Onde o apartamento da sessão fica guardado | decided | A — `state` da sessão, com `user_id` fixo | — | — | Tools de reservas e visitantes que usam o apartamento da sessão e nunca expõem dados de outro apartamento, nem ao informar que uma data está ocupada |
| regra-e-regra/TD-10 | phase | Backend | Respostas de erro da API | decided | A — formato do FastAPI, e `200` quando a tool já produziu resultado | fastapi | — | API com as rotas de sessões, mensagens, confirmações, eventos e verificação, seguindo caminhos, campos, formatos e códigos de status do enunciado |

_Source files:_

- regra-e-regra — `docs/decisions/technical-decisions-regra-e-regra.md` (scope_type: phase, related_phases: [1])

## Capability Coverage

| Capability (from project-plan.md) | Covered by |
|-----------------------------------|------------|
| Dados do condomínio carregados de `dados/` sem alterar os arquivos, com mudanças persistidas e um comando que restaura reservas e visitantes ao estado inicial | regra-e-regra/TD-03 |
| Exclusividade de uma reserva ativa por área e data garantida no instante da gravação, com recusa normal para quem perde a disputa e código de reserva que nunca se repete | regra-e-regra/TD-04 |
| Tools de reservas e visitantes que usam o apartamento da sessão e nunca expõem dados de outro apartamento, nem ao informar que uma data está ocupada | regra-e-regra/TD-09 |
| Agente principal que distribui o trabalho entre pelo menos dois especialistas | regra-e-regra/TD-01, regra-e-regra/TD-07 |
| Confirmação obrigatória para reserva com taxa e autorização de visitante, pendente até a resposta pela API, executada uma única vez quando aprovada e sem efeito quando negada | regra-e-regra/TD-02, regra-e-regra/TD-08 |
| API com as rotas de sessões, mensagens, confirmações, eventos e verificação, seguindo caminhos, campos, formatos e códigos de status do enunciado | regra-e-regra/TD-02, regra-e-regra/TD-10 |
| Regulamento consultado sob demanda, sem trechos de capítulos de outros assuntos nos eventos da sessão e sem o texto nas instruções do agente principal | regra-e-regra/TD-05 |
| Conversas, eventos, confirmações pendentes e dados do condomínio preservados após o reinício da API | regra-e-regra/TD-03, regra-e-regra/TD-08 |
| Execução reproduzível a partir de um clone limpo, com versões fixadas, `.env.example`, fluxo do avaliador aprovado e README com Arquitetura, Garantias e Como rodar | regra-e-regra/TD-06, regra-e-regra/TD-07, regra-e-regra/TD-08 |

## Decisions Detail

### regra-e-regra/TD-01

**Recommendation:** na 2.17.1 ela e a B passaram em todos os cenários; a A elimina o laço e faz toda mensagem começar no mesmo agente. Perde-se o encadeamento de especialistas na mesma mensagem, que nenhum passo do avaliador exige. Se a TD-06 ficar numa versão antiga, a escolha passa a ser a B.
**Libraries:** —

### regra-e-regra/TD-02

**Recommendation:** passou em todos os cenários com a TD-01 A e a TD-06 A, sem estado extra. A opção B só acrescenta eventos nessa versão. O custo é a janela de queda do processo durante a aprovação: a ação pode se perder ou ficar gravada sem aviso na conversa, mas nada é gravado sem confirmação.
**Libraries:** —

### regra-e-regra/TD-03

**Recommendation:** atende às garantias com o mínimo de passos no clone limpo. A e B tiveram os mesmos resultados; a A evita a dependência extra e a ressalva da documentação. WAL, versão do esquema e restauração com a API no ar ainda não foram testados.
**Libraries:** —

### regra-e-regra/TD-04

**Recommendation:** a regra vira propriedade do banco no instante da gravação, exatamente o que a Garantia 5 pede, e o código único sai da mesma tabela. O par `(sessao_id, chamada_id)` é uma segunda barreira, além da checagem de pendência da TD-02. O teste confirmou que o id se mantém após a aprovação; o índice parcial e a restrição única do par ainda não foram testados.
**Libraries:** —

### regra-e-regra/TD-05

**Recommendation:** é a única em que o erro do modelo ao escolher o capítulo não chega à sessão. A limitação de `AgentTool` com confirmações não se aplica, porque este especialista só lê.
**Libraries:** —

### regra-e-regra/TD-06

**Recommendation:** é onde o mecanismo da Garantia 1 se mostrou mais sólido. Condiciona a TD-01 e a TD-02: trocar de versão exige repetir o teste.
**Libraries:** google-adk

### regra-e-regra/TD-07

**Recommendation:** equilíbrio entre custo e risco, por descrição oficial e não por medição. Nenhum modelo real foi testado; confirme com o fluxo do avaliador antes de fechar a entrega.
**Libraries:** —

### regra-e-regra/TD-08

**Recommendation:** as garantias são determinísticas e merecem teste determinístico; o fluxo real, repetido algumas vezes, cobre o que varia.
**Libraries:** pytest

### regra-e-regra/TD-09

**Recommendation:** nada na aplicação dá ao modelo um caminho para escrever no `state`, e evita uma tabela extra. A B é um pouco mais rígida, ao custo desse mapa.
**Libraries:** —

### regra-e-regra/TD-10

**Recommendation:** depois que a tool gravou, a resposta diz o que o código sabe, em vez de sugerir uma falha que não houve. O formato do FastAPI basta, porque o enunciado só confere os status. O custo é manter os textos fixos e tratar os dois tipos de falha do modelo, por exceção e por `error_code`. Cota esgotada também vira `503`, e não `429`, porque o limite é da nossa conta no Gemini, não do morador.
**Libraries:** fastapi

## Inherited Decisions Detail

_No inherited TD details._

## Inherited Conventions

_None. Phase 01 is the first phase._

## Inherited Deferred Capabilities

_No inherited deferred capabilities._

## Non-UI / Deferred Capabilities

_None._

## Testing Requirements

### aurora

_No testing guide available — layer requirements deferred to implementation._
