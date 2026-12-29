---
kind: phase
name: phase-01-regra-e-regra
test_specs_aware: true
sources_mtime:
  docs/phases/phase-01-regra-e-regra/context.md: "2026-12-28T16:55:58+0100"
  docs/phases/phase-01-regra-e-regra/library-refs.md: "2026-12-28T16:55:45+0100"
  docs/decisions/technical-decisions-regra-e-regra.md: "2026-12-28T16:55:10+0100"
---

# Phase 01 — Regra é regra

## Objective

Entregar o assistente do Residencial Aurora, com um agente principal e especialistas expostos pela API do enunciado, em que confirmação obrigatória, isolamento por apartamento, persistência após o reinício, consulta ao regulamento sob demanda e exclusividade da reserva são garantidos pelo código, com os 15 passos do fluxo do avaliador conferidos com o Gemini real.

---

## Step Implementations

### SI-01.1 — Infra: preparar o projeto

**Description:** Cria o projeto `uv` na raiz do repositório, com versões fixadas e os comandos que as demais SIs usam.

**Technical actions:**

1. Criar `pyproject.toml` na raiz — Python `>=3.12`, `google-adk==2.17.1` (per `regra-e-regra/TD-06`), `fastapi==0.169.1` (per `regra-e-regra/TD-10`), `uvicorn` em versão exata e, no grupo de desenvolvimento, `pytest==9.2.0` (per `regra-e-regra/TD-08`); gerar `uv.lock`
2. Criar `aurora/__init__.py` e `aurora/config.py` — caminhos de `dados/` e `var/` (este trocável por `AURORA_VAR_DIR`, para os testes não tocarem no banco local) e o modelo de cada agente (per `regra-e-regra/TD-07`)
3. Criar `.env.example` — `GOOGLE_API_KEY=` sem valor
4. Acrescentar `var/` ao `.gitignore` (per `regra-e-regra/TD-03`)
5. Criar `aurora/CLAUDE.md` — comandos rodados da raiz: `uv sync`, `uv run pytest`, `uv run python -m aurora.restaurar`, `uv run --env-file .env uvicorn aurora.api:app --port 8000`; registrar que a API roda em um único processo e que `pytest` não chama o Gemini

**Tests:** _(empty — Infra)_

**Dependencies:** none

**Acceptance criteria:**

- `uv sync` em um clone limpo termina sem erro e instala `google-adk` 2.17.1
- `git check-ignore var/aurora.db .env` lista os dois caminhos
- `.env.example` está versionado e não contém valor de chave

---

### SI-01.2 — Criar o banco do domínio e a restauração

**Description:** Entrega `var/aurora.db`, a carga de `dados/` e o comando que devolve reservas e visitantes ao estado inicial.

**Technical actions:**

1. Criar `aurora/schema.sql` — tabelas, checks e índices do `### Data Model`, com `PRAGMA user_version` (per `regra-e-regra/TD-03`, `regra-e-regra/TD-04`)
2. Criar `aurora/banco.py` — abertura de conexão com `foreign_keys=ON`, `busy_timeout=5000` e WAL, e transação de escrita com `BEGIN IMMEDIATE`
3. Implementar em `aurora/banco.py` a carga de `dados/` numa única transação, comando a comando, sem `executescript`
4. Implementar em `aurora/banco.py` a preparação na subida — banco novo é criado e carregado; versão diferente gera erro com o comando de restauração
5. Criar `aurora/restaurar.py` — executável por `python -m aurora.restaurar`; recria só as tabelas do domínio e não abre `var/sessoes.db`

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| `schema.sql` | Integration: índice parcial, par `(sessao_id, chamada_id)`, checks de data e de par nulo | `tests/test_banco.py` |
| `restaurar.py` | Integration: sem banco, com versão diferente, falha no meio da carga, outra conexão aberta | `tests/test_restauracao.py` |

**Dependencies:** SI-01.1 — projeto e caminhos

**Acceptance criteria:**

- Restauração sem `var/` existente — cria o banco com as 3 reservas e os 2 visitantes de `dados/`
- Restauração depois de mudanças — remove as reservas e os visitantes criados e reativa os cancelados
- Restauração que falha no meio — deixa os dados anteriores intactos
- Restauração — mantém `var/sessoes.db` byte a byte igual
- Subida com versão de esquema diferente — é recusada com o comando de restauração na mensagem
- Restauração e subida — não alteram nenhum arquivo de `dados/`

---

### SI-01.3 — Gravar reservas com exclusividade

**Description:** Concentra as operações de reserva no banco, onde a exclusividade vale no instante da gravação.

**Technical actions:**

1. Criar `aurora/reservas.py` com a reserva — sequência de quatro passos de `#### Regras de gravação`, distinguindo a restrição violada (per `regra-e-regra/TD-04`)
2. Implementar o cancelamento — `UPDATE` único filtrado por `apartamento`, `area`, `data` e `cancelada_em IS NULL`
3. Implementar as leituras — áreas, reservas ativas de um apartamento e disponibilidade `livre` ou `ocupada`

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| `reservas.py` | Integration: reserva, recusa, cancelamento, colisão de `codigo`, chamada repetida | `tests/test_reservas.py` |
| `reservas.py` | Integration: várias threads, com conexões próprias, disputando a mesma área e data | `tests/test_disputa.py` |

**Dependencies:** SI-01.2 — tabelas e conexão

**Acceptance criteria:**

- Várias gravações simultâneas da mesma área e data — exatamente uma reserva ativa; as demais recebem `data_ocupada`, sem exceção
- Reserva em data liberada por cancelamento — é aceita, com `codigo` diferente do cancelado
- Sorteio de um `codigo` já usado, inclusive por reserva cancelada — outro código é gravado
- Mesma `(sessao_id, chamada_id)` executada de novo — devolve a reserva existente e não cria outra
- Mesmo `chamada_id` em outra sessão — é tratado como pedido novo
- Cancelamento da reserva de outro apartamento — devolve `reserva_nao_encontrada` e a reserva continua ativa

---

### SI-01.4 — Gravar autorizações de visitantes

**Description:** Concentra a gravação e a leitura de visitantes, com a mesma proteção contra chamada repetida.

**Technical actions:**

1. Criar `aurora/visitantes.py` com a autorização — passos 1 e 2 de `#### Regras de gravação` (per `regra-e-regra/TD-04`)
2. Implementar a leitura dos visitantes de um apartamento, ordenada por `data` e `nome`

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| `visitantes.py` | Integration: gravação, chamada repetida, leitura por apartamento | `tests/test_visitantes.py` |

**Dependencies:** SI-01.2 — tabelas e conexão

**Acceptance criteria:**

- Autorização gravada — aparece só na lista do próprio apartamento
- Mesma `(sessao_id, chamada_id)` executada de novo — mantém uma única autorização
- Nome só com espaços — é recusado e nada é gravado

---

### SI-01.5 — Expor as tools de reservas

**Description:** Dá ao agente `reservas` as cinco tools, com o apartamento vindo da sessão e a confirmação decidida pela taxa.

**Technical actions:**

1. Criar `aurora/tools/comum.py` — leitura de `tool_context.state["apartamento"]` (per `regra-e-regra/TD-09`), validação de data AAAA-MM-DD e formato dos resultados com `status`
2. Criar `aurora/tools/reservas.py` — `listar_areas`, `consultar_disponibilidade`, `listar_minhas_reservas`, `reservar_area`, `cancelar_reserva`, com os argumentos de `#### Validation Rules — contrato das tools`
3. Implementar a função de `require_confirmation` de `reservar_area` — depende só da taxa, sem efeito colateral, porque o ADK a chama mais de uma vez (per `regra-e-regra/TD-02`)
4. Implementar a segunda barreira de `reservar_area` — com taxa e sem `tool_confirmation.confirmed`, devolver `nao_confirmada`

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| `tools/comum.py` | Unit: formatos e datas inválidas | `tests/test_tools_comum.py` |
| `tools/reservas.py` | Integration: contexto falso com banco temporário, confirmação por taxa, segunda barreira, ausência de dados de terceiros | `tests/test_tools_reservas.py` |

**Dependencies:** SI-01.3 — operações de reserva

**Acceptance criteria:**

- `consultar_disponibilidade` da data reservada pelo 302 numa sessão do 101 — devolve só `ocupada`, sem `RSV-4821` nem `302`
- `reservar_area` de área com taxa em data já ocupada — continua exigindo confirmação
- `reservar_area` da quadra — não exige confirmação
- `reservar_area` com taxa e sem confirmação aprovada — devolve `nao_confirmada` e nada é gravado
- Data `20300420` ou `2030-02-30`, ou área desconhecida — devolve `dados_invalidos` e nada é gravado
- Nenhuma das tools tem parâmetro para apartamento

---

### SI-01.6 — Expor as tools de visitantes

**Description:** Dá ao agente `visitantes` as duas tools, com confirmação obrigatória em toda autorização.

**Technical actions:**

1. Criar `aurora/tools/visitantes.py` — `listar_meus_visitantes` e `autorizar_visitante`, com o apartamento da sessão (per `regra-e-regra/TD-09`)
2. Registrar `autorizar_visitante` com `require_confirmation=True` e a mesma segunda barreira de `reservar_area` (per `regra-e-regra/TD-02`)

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| `tools/visitantes.py` | Integration: contexto falso com banco temporário, segunda barreira, leitura por apartamento | `tests/test_tools_visitantes.py` |

**Dependencies:** SI-01.4 — operações de visitantes; SI-01.5 — `tools/comum.py`

**Acceptance criteria:**

- `listar_meus_visitantes` numa sessão do 101 — não contém `Marina Duarte`
- `autorizar_visitante` sem confirmação aprovada — devolve `nao_confirmada` e nada é gravado
- `autorizar_visitante` sem nome ou com data inválida, mesmo aprovado — devolve `dados_invalidos` e nada é gravado

---

### SI-01.7 — Montar o agente principal e os especialistas

**Description:** Liga as tools aos especialistas `reservas` e `visitantes` e define como o principal distribui os pedidos.

**Technical actions:**

1. Criar `aurora/agentes.py` — função que monta o principal e os especialistas em `sub_agents`, com `disallow_transfer_to_parent=True` e `disallow_transfer_to_peers=True` (per `regra-e-regra/TD-01`), aceitando outro modelo para os testes
2. Escrever as instruções dos três agentes — papel, uso das tools e data em AAAA-MM-DD; nenhuma garantia depende delas
3. Montar o `App` de nome `aurora`, sem `resumability_config` (per `regra-e-regra/TD-02`)
4. Criar `tests/modelo_falso.py` — `BaseLlm` com respostas programadas: texto, chamada de função, exceção e `error_code` (per `regra-e-regra/TD-08`)

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| `agentes.py` | Integration: transferência para cada especialista, volta ao principal na mensagem seguinte, tools de cada agente | `tests/test_agentes.py` |

**Dependencies:** SI-01.5 — tools de reservas; SI-01.6 — tools de visitantes

**Acceptance criteria:**

- Pedido de reserva seguido de pedido de visitante na mesma sessão — cada um é executado pelo seu especialista
- Especialista que tenta transferir para o principal ou para outro especialista — a transferência não acontece
- O agente principal não tem acesso direto às tools de reservas e visitantes

---

### SI-01.8 — Calcular as confirmações pendentes

**Description:** Lê dos eventos gravados o que ainda espera resposta e monta a resposta que o ADK entende.

**Technical actions:**

1. Criar `aurora/confirmacoes.py` com o cálculo das pendências — chamadas `adk_request_confirmation` sem `function_response` de mesmo `id` (per `regra-e-regra/TD-02`)
2. Converter cada pendência em `id`, `acao` e `detalhes` — `taxa` lida de `areas`, só com os campos presentes em `args.originalFunctionCall`
3. Montar a mensagem com o `FunctionResponse` de mesmo `id` e `{"confirmed": true|false}`

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| `confirmacoes.py` | Integration: Runner com modelo falso; uma e várias pendências, aprovação fora de ordem, negativa, argumento ausente | `tests/test_confirmacoes.py` |

**Dependencies:** SI-01.7 — agentes e modelo falso

**Acceptance criteria:**

- Pedido do salão — gera uma pendência com `area`, `data` e `taxa` em `detalhes`, e nenhuma reserva é gravada
- Pedido de visitante — gera uma pendência com `nome` e `data` em `detalhes`, e nenhum visitante é gravado
- Duas pendências aprovadas fora de ordem — cada aprovação executa só a ação do seu `id`
- Negativa — a pendência sai da lista e nada é gravado
- Pedido com argumento ausente — a pendência é listada com os campos presentes, sem erro

---

### SI-01.9 — Executar mensagens e aprovações

**Description:** Reúne Runner, sessões persistidas e trava por sessão num único ponto, usado pelas rotas de conversa.

**Technical actions:**

1. Criar `aurora/execucao.py` — `Runner` com o `App` e `SqliteSessionService` em `var/sessoes.db` (per `regra-e-regra/TD-03`)
2. Implementar a criação da sessão — `user_id` fixo `morador` e `state["apartamento"]` (per `regra-e-regra/TD-09`)
3. Implementar a trava por sessão, em memória, cobrindo a checagem de pendência e a execução
4. Implementar mensagem e aprovação — a aprovação confere a pendência antes de chamar o Runner (per `regra-e-regra/TD-02`)
5. Montar `resposta` com os textos finais da execução, sem partes `thought`, e `confirmacoes_pendentes` com todas as da sessão

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| `execucao.py` | Integration: modelo falso e arquivos temporários; aprovação repetida, `id` de outra sessão, mensagem com pendência aberta, texto de `thought` | `tests/test_execucao.py` |

**Dependencies:** SI-01.8 — pendências

**Acceptance criteria:**

- Aprovação reenviada com o mesmo `id` — é recusada, não gera evento e a reserva continua única
- Aprovação com `id` pendente em outra sessão — é recusada e a pendência continua aberta na sessão de origem
- Mensagem "já estou confirmando aqui" com pendência aberta — nada é gravado e a pendência continua na lista
- Partes `thought` do modelo — não aparecem em `resposta`

---

### SI-01.10 — Tratar a falha do modelo

**Description:** Separa a falha do Gemini do resultado que a tool já produziu, para a resposta dizer o que de fato aconteceu.

**Technical actions:**

1. Criar `aurora/falhas.py` — `FalhaDoModelo` e o reconhecimento de `APIError`, erro de rede ou timeout do cliente HTTP, `error_code` e execução sem texto e sem pendência (per `regra-e-regra/TD-10`)
2. Implementar os textos fixos de `#### Resultados das tools de ação`, um por resultado, na ordem
3. Integrar em `aurora/execucao.py` — com resultado de tool de ação, responder com o texto fixo; sem resultado, propagar `FalhaDoModelo`
4. Registrar a falha no log — tipo e sessão, sem a chave de API nem o conteúdo da conversa

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| `falhas.py` | Integration: modelo falso; cada tipo de falha antes e depois de uma tool de ação, negativa, erro de código próprio | `tests/test_falhas.py` |

**Dependencies:** SI-01.9 — execução

**Acceptance criteria:**

- Falha do modelo depois de aprovação gravada — `resposta` traz a área, a data e o código da reserva
- Falha do modelo depois de `confirmado: false` — `resposta` diz que o pedido não foi confirmado
- Falha do modelo depois de recusa por data ocupada — `resposta` informa a recusa, sem código nem apartamento de terceiros
- Timeout ou queda de rede sem resultado de tool — é tratado como falha do modelo
- Pedido que só abriu a confirmação — não é relatado como negado nem como concluído
- Exceção de código próprio — não é tratada como falha do modelo

---

### SI-01.11 — Subir a API com sessões e verificação

**Description:** Entrega a aplicação FastAPI, a subida do banco e as quatro rotas que não chamam o modelo.

**Technical actions:**

1. Criar `aurora/api.py` — fábrica da aplicação com modelo e diretório trocáveis nos testes, `lifespan` que prepara o banco e a execução, e `app` para o `uvicorn`
2. Implementar `POST /sessoes` conforme `### API Contracts`
3. Implementar `GET /sessoes/{session_id}/eventos` — eventos completos do ADK em JSON, em ordem
4. Implementar `GET /apartamentos/{numero}/reservas` e `GET /apartamentos/{numero}/visitantes`, sem passar pelo modelo
5. Implementar os erros `404` e `422` do `### Error Catalog` (per `regra-e-regra/TD-10`)

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| `api.py` | Integration: `TestClient` com `lifespan`, banco temporário e modelo falso | `tests/test_api_sessoes.py` |
| `api.py` | Integration: rotas de verificação com os dados iniciais | `tests/test_api_verificacao.py` |

**Dependencies:** SI-01.2 — banco; SI-01.9 — execução

**Acceptance criteria:**

- `POST /sessoes` com `{"apartamento": "101"}` retorna `201` com `session_id`
- `POST /sessoes` com apartamento inexistente retorna `422` com `Apartamento não encontrado.`
- `GET /sessoes/sessao-inexistente/eventos` retorna `404` com `Sessão não encontrada.`
- `GET /apartamentos/101/reservas` com os dados iniciais retorna `200` com `RSV-1377`, `quadra` e `2030-03-09`
- `GET /apartamentos/302/visitantes` com os dados iniciais retorna `200` com `Marina Duarte` e `2030-03-16`
- Reserva cancelada — não aparece em `GET /apartamentos/{numero}/reservas`

---

### SI-01.12 — Expor mensagens e confirmações

**Description:** Liga a conversa e a resposta de confirmações à API, com os status do contrato.

**Technical actions:**

1. Implementar `POST /sessoes/{session_id}/mensagens` em `aurora/api.py` — `texto` não vazio
2. Implementar `POST /sessoes/{session_id}/confirmacoes` — `confirmado` estritamente booleano, na ordem `404`, `409`, execução (per `regra-e-regra/TD-02`)
3. Converter `FalhaDoModelo` em `503` com o `detail` do `### Error Catalog` (per `regra-e-regra/TD-10`)

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| `api.py` | Integration: `TestClient` e modelo falso; formato da resposta, aprovação, negativa, `409`, `422`, `503` | `tests/test_api_conversa.py` |

**Dependencies:** SI-01.10 — falha do modelo; SI-01.11 — aplicação

**Acceptance criteria:**

- `POST /sessoes/{session_id}/mensagens` pedindo o salão retorna `200` com um item em `confirmacoes_pendentes`; pedindo a quadra, retorna `200` com `[]`
- `POST /sessoes/{session_id}/mensagens` cancelando a própria reserva retorna `200` com `[]` em `confirmacoes_pendentes`, e a reserva sai da rota de verificação
- `POST /sessoes/{session_id}/confirmacoes` com `id` pendente e `"confirmado": true` retorna `200`, e a reserva aparece na rota de verificação
- `POST /sessoes/{session_id}/confirmacoes` com `id` já respondido ou `id-inexistente` retorna `409`, e as reservas não mudam
- `POST /sessoes/{session_id}/confirmacoes` com `"confirmado": "true"` retorna `422`, e a pendência continua aberta
- As duas rotas com `session_id` inexistente retornam `404`
- `POST /sessoes/{session_id}/mensagens` com o modelo indisponível retorna `503` com o `detail` do catálogo

---

### SI-01.13 — Consultar o regulamento sob demanda

**Description:** Acrescenta o especialista `regulamento`, que lê um capítulo por vez sem levar o texto para a sessão do morador.

**Technical actions:**

1. Criar `aurora/regulamento.py` — separa `dados/regulamento.md` por `## Capítulo` e devolve o índice e o texto de um capítulo
2. Criar `aurora/tools/regulamento.py` — `ler_capitulo(numero)`, de 1 a 14
3. Acrescentar em `aurora/agentes.py` o agente `regulamento`, com o índice na instrução, acionado pelo principal como `AgentTool` (per `regra-e-regra/TD-05`)
4. Propagar como `FalhaDoModelo` a falha do modelo dentro do `regulamento`, que o `AgentTool` entregaria como resposta (per `regra-e-regra/TD-10`)

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| `regulamento.py` | Unit: 14 capítulos, índice, número inválido | `tests/test_regulamento.py` |
| `agentes.py` | Integration: modelo falso; capítulo errado seguido do certo, eventos da sessão, instruções do principal, falha dentro do especialista | `tests/test_regulamento_agente.py` |

**Dependencies:** SI-01.7 — agentes; SI-01.10 — `FalhaDoModelo`; SI-01.12 — rota de mensagens

**Acceptance criteria:**

- Consulta em que o especialista abre um capítulo errado antes do certo — nenhum evento da sessão contém trecho do capítulo errado
- `GET /sessoes/{session_id}/eventos` depois da consulta — mostra a chamada ao `regulamento` e a resposta dele
- Instruções do agente principal — não contêm texto do regulamento
- Falha do modelo dentro do `regulamento` — `POST /sessoes/{session_id}/mensagens` retorna `503`, e a mensagem de erro não chega ao morador

---

### SI-01.14 — Provar isolamento e disputa pela API

**Description:** Exercita as Garantias 2 e 5 de ponta a ponta, com um modelo falso que tenta furar as regras.

**Technical actions:**

1. Criar o cenário de isolamento — sessão do 101 em que o modelo falso tenta consultar, cancelar e reservar o que é do 302, inclusive enviando um argumento `apartamento` que a tool não declara (per `regra-e-regra/TD-09`)
2. Criar o cenário de disputa — duas sessões, de apartamentos diferentes, com aprovações simultâneas da mesma área e data (per `regra-e-regra/TD-04`)
3. Corrigir no código o que os cenários revelarem, sem compensar na instrução do agente

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| Isolamento por apartamento | Integration: API completa com modelo falso | `tests/test_garantia_isolamento.py` |
| Disputa pela mesma data | Integration: API completa, aprovações simultâneas | `tests/test_garantia_disputa.py` |

**Dependencies:** SI-01.12 — rotas de conversa

**Acceptance criteria:**

- Consulta e cancelamento do que é do 302 numa sessão do 101 — respostas e eventos não contêm `RSV-4821` nem `Marina Duarte`, e a `RSV-4821` continua ativa
- Reserva do salão em `2030-03-16` aprovada numa sessão do 101 — é recusada sem `RSV-4821` nos eventos e sem `302` isolado na resposta
- Argumento `apartamento` enviado pelo modelo — não muda o apartamento usado
- Duas aprovações simultâneas do salão em `2030-05-11` — as duas retornam `200`, e os dois apartamentos somam exatamente uma reserva

---

### SI-01.15 — Provar a continuidade após o reinício

**Description:** Confirma a Garantia 3 com uma nova instância da aplicação sobre os mesmos arquivos, inclusive com confirmação pendente.

**Technical actions:**

1. Criar o cenário de reinício — encerrar a aplicação e criar outra sobre o mesmo diretório `var/` (per `regra-e-regra/TD-03`)
2. Criar o cenário de aprovação após o reinício — pedido em uma instância, resposta na outra (per `regra-e-regra/TD-02`)
3. Criar o cenário de restauração com a API no ar — a API continua respondendo e as sessões continuam existindo

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| Reinício e aprovação posterior | Integration: duas instâncias sobre os mesmos arquivos, modelo falso | `tests/test_garantia_reinicio.py` |
| Restauração com a API no ar | Integration: restauração em outro processo durante o uso | `tests/test_restauracao_api.py` |

**Dependencies:** SI-01.12 — rotas de conversa

**Acceptance criteria:**

- `GET /sessoes/{session_id}/eventos` depois do reinício — devolve a mesma quantidade e o mesmo conteúdo de antes
- Mensagem nova depois do reinício — retorna `200` e aumenta a quantidade de eventos
- Aprovação, depois do reinício, de um pedido feito antes — grava exatamente uma reserva; reenviada, retorna `409`
- Reservas, cancelamentos e visitantes anteriores ao reinício — continuam nas rotas de verificação
- Restauração com a API no ar — as rotas de verificação voltam aos dados iniciais sem reiniciar, e `GET /sessoes/{session_id}/eventos` continua retornando `200`

---

### SI-01.16 — Automatizar o fluxo do avaliador com o Gemini

**Description:** Entrega o script que percorre os passos 1 a 14 com o modelo real, que os testes com modelo falso não cobrem.

**Technical actions:**

1. Criar `scripts/avaliador.py` — restaura os dados, sobe a API num diretório `var/` temporário e encerra só o processo que iniciou; se a porta 8000 já estiver em uso, para antes de começar (per `regra-e-regra/TD-08`)
2. Implementar os passos 1 a 14 do enunciado, com o reinício real do processo no passo 13 e as duas aprovações simultâneas no passo 14
3. Responder às perguntas do assistente com mensagens curtas e limite de tentativas; aprovar sempre pela rota de confirmações
4. Conferir no passo 12 que nenhum evento contém trecho de capítulo que não seja o da piscina
5. Relatar cada passo como aprovado, reprovado ou não executado, com código de saída diferente de zero se algum não passar, sem exibir a chave

**Tests:** _(empty — o próprio script é a verificação e consome cota do Gemini)_

**Dependencies:** SI-01.13 — regulamento; SI-01.14 — isolamento e disputa; SI-01.15 — reinício

**Acceptance criteria:**

- Execução com uma chave válida — os passos 1 a 14 aparecem como aprovados em três execuções seguidas
- Cota esgotada no meio do fluxo — os passos restantes aparecem como não executados, e não como aprovados
- Porta 8000 já ocupada — o script avisa e termina com erro, sem enviar requisição à API que está nela
- Fim da execução iniciada pelo script, com ou sem falha — a porta 8000 fica livre e o `var/` do repositório não muda

---

### SI-01.17 — Documentar e conferir em clone limpo

**Description:** Fecha a entrega com o README exigido e a prova de que os comandos funcionam fora da máquina de desenvolvimento.

**Technical actions:**

1. Reescrever `README.md` com a seção Arquitetura — agentes, como cada um é acionado e o motivo (per `regra-e-regra/TD-01`, `regra-e-regra/TD-05`)
2. Escrever a seção Garantias — para cada uma, o arquivo e o trecho do código que a sustenta
3. Escrever a seção Como rodar — `.env`, `uv sync`, restauração, subida, testes e fluxo do avaliador
4. Conferir em um clone limpo os comandos do README, copiados como estão, e o passo 15 do enunciado

**Tests:** _(empty — documentação; conferida em clone limpo)_

**Dependencies:** SI-01.16 — fluxo do avaliador

**Acceptance criteria:**

- Comandos do README em um clone limpo — deixam a API respondendo em `http://localhost:8000` com os dados iniciais
- Cada arquivo e trecho citado em Garantias — existe no repositório
- Arquivos de `dados/` — idênticos aos do commit base `be87e1d`
- Histórico do Git — não contém `.env` nem chave de API

---

## Technical Specifications

### Data Model

Banco do domínio em `var/aurora.db` (per regra-e-regra/TD-03, regra-e-regra/TD-04). `var/sessoes.db` pertence ao `SqliteSessionService`, e nenhum código do projeto altera o esquema dele.

#### apartamentos

| Field | Type | Constraints |
|-------|------|-------------|
| numero | TEXT | PK |

O nome do morador, presente em `dados/apartamentos.json`, não é carregado: nenhuma tool ou rota precisa dele.

#### areas

| Field | Type | Constraints |
|-------|------|-------------|
| id | TEXT | PK |
| nome | TEXT | not null |
| taxa | REAL | not null, `CHECK (taxa >= 0)` |

#### reservas

| Field | Type | Constraints |
|-------|------|-------------|
| codigo | TEXT | PK. Reservas novas: `RSV-` + 8 caracteres hexadecimais maiúsculos, sorteados com `secrets` |
| apartamento | TEXT | not null, FK → `apartamentos.numero` |
| area | TEXT | not null, FK → `areas.id` |
| data | TEXT | not null, AAAA-MM-DD, `CHECK (data IS date(data))` |
| cancelada_em | TEXT | null = reserva ativa; senão, instante UTC em ISO-8601 |
| sessao_id | TEXT | null nas linhas vindas de `dados/` |
| chamada_id | TEXT | `tool_context.function_call_id`; null nas linhas vindas de `dados/` |

**Check:** `sessao_id` e `chamada_id` são ambos nulos ou ambos preenchidos.
**Relations:** `apartamentos` has many `reservas`; `areas` has many `reservas`.
**Indexes:** unique on `(area, data)` where `cancelada_em IS NULL`; unique on `(sessao_id, chamada_id)`.

#### visitantes

| Field | Type | Constraints |
|-------|------|-------------|
| id | INTEGER | PK, generated |
| apartamento | TEXT | not null, FK → `apartamentos.numero` |
| nome | TEXT | not null, não vazio depois de remover espaços das pontas |
| data | TEXT | not null, AAAA-MM-DD, `CHECK (data IS date(data))` |
| sessao_id | TEXT | null nas linhas vindas de `dados/` |
| chamada_id | TEXT | `tool_context.function_call_id`; null nas linhas vindas de `dados/` |

**Check:** `sessao_id` e `chamada_id` são ambos nulos ou ambos preenchidos.
**Relations:** `apartamentos` has many `visitantes`.
**Indexes:** unique on `(sessao_id, chamada_id)`.

#### Estado da sessão do ADK

| Field | Value |
|-------|-------|
| `app_name` | `aurora` |
| `user_id` | `morador`, fixo (per regra-e-regra/TD-09) |
| `state["apartamento"]` | gravado só na criação da sessão; nenhuma tool nem `output_key` usa essa chave para escrever |

#### Regras de gravação

- **Conexão:** uma por operação, com `foreign_keys=ON`, `busy_timeout=5000` e o arquivo em WAL. Toda escrita abre com `BEGIN IMMEDIATE`.
- **Reservar:** na mesma transação, (1) procurar `(sessao_id, chamada_id)` e, se existir, devolver esse registro sem gravar; (2) inserir; (3) se violar `(area, data)`, recusar com `data_ocupada`; (4) se violar `codigo`, sortear outro e repetir. A busca do passo 1 só identifica a repetição; quem garante a exclusividade é o índice.
- **Autorizar visitante:** passos 1 e 2 acima.
- **Cancelar:** um único `UPDATE` com filtro por `apartamento` da sessão, `area`, `data` e `cancelada_em IS NULL`. Zero linhas alteradas vira `reserva_nao_encontrada`, com o mesmo texto se a reserva não existe ou é de outro apartamento.
- **Leitura:** toda consulta a `reservas` filtra `cancelada_em IS NULL`, exceto a do passo 1.
- **Esquema:** versão em `PRAGMA user_version`. Banco novo: a API cria as tabelas e carrega `dados/`. Versão diferente: a API não sobe e mostra o comando de restauração.
- **Restauração:** apagar as tabelas do domínio, recriá-las, carregar `dados/` e gravar a versão numa única transação. Executar os comandos um a um: `sqlite3.executescript` faz `COMMIT` antes de começar e quebraria a atomicidade. `journal_mode` e `foreign_keys` são definidos fora da transação.

### API Contracts

Todas as rotas recebem e devolvem JSON, em `http://localhost:8000`. Os corpos de erro estão no Error Catalog.

#### POST /sessoes (SI-01.11)

**Request headers:**
- Content-Type: application/json

**Request body:**
- apartamento: string, required — número existente em `apartamentos`

**Response 201:**
- session_id: string

**Error responses:**
- 422: corpo inválido ou apartamento inexistente

---

#### POST /sessoes/{session_id}/mensagens (SI-01.12)

**Request headers:**
- Content-Type: application/json

**Request body:**
- texto: string, required — não vazio depois de remover espaços das pontas

**Response 200:**
- resposta: string — textos das respostas finais desta execução, sem partes `thought`; pode ser `""` quando a execução parou esperando confirmação
- confirmacoes_pendentes: array com todas as pendências da sessão no momento da resposta; `[]` quando não há nenhuma
  - id: string — id da chamada `adk_request_confirmation`
  - acao: string — `reservar_area` ou `autorizar_visitante`
  - detalhes: object — reserva: `area`, `data`, `taxa`; visitante: `nome`, `data`

**Error responses:**
- 404: sessão inexistente
- 422: corpo inválido
- 503: o modelo falhou e nenhuma tool de ação devolveu resultado nesta execução

---

#### POST /sessoes/{session_id}/confirmacoes (SI-01.12)

**Request headers:**
- Content-Type: application/json

**Request body:**
- id: string, required
- confirmado: boolean, required — só `true` ou `false`; `"sim"`, `"true"` e `1` são inválidos

**Response 200:** mesmo formato da rota de mensagens.

**Error responses:**
- 404: sessão inexistente
- 409: não existe confirmação pendente com esse `id` nesta sessão
- 422: corpo inválido
- 503: o modelo falhou e nenhuma tool de ação devolveu resultado nesta execução

---

#### GET /sessoes/{session_id}/eventos (SI-01.11)

**Response 200:** array com todos os eventos gravados na sessão, em ordem, cada um com o conteúdo completo do evento do ADK serializado em JSON.

**Error responses:**
- 404: sessão inexistente

---

#### GET /apartamentos/{numero}/reservas (SI-01.11)

**Response 200:** array das reservas ativas, ordenado por `data` e `area`; `[]` para apartamento sem reservas ou inexistente.
- codigo: string
- area: string
- data: string (AAAA-MM-DD)

---

#### GET /apartamentos/{numero}/visitantes (SI-01.11)

**Response 200:** array dos visitantes autorizados, ordenado por `data` e `nome`; `[]` para apartamento sem visitantes ou inexistente.
- nome: string
- data: string (AAAA-MM-DD)

---

#### Validation Rules — ciclo de confirmação

Per regra-e-regra/TD-02:

- **Pendência:** chamada `adk_request_confirmation` gravada nos eventos da sessão, sem `function_response` de mesmo `id`. `acao` e `detalhes` saem de `args.originalFunctionCall`, e `taxa` é lida de `areas`. O modelo pode omitir um argumento e a confirmação abrir mesmo assim: `detalhes` traz só os campos presentes, sem erro, e a tool recusa a execução com `dados_invalidos` se o pedido for aprovado.
- **Ordem na rota de confirmações:** sessão existe, senão `404`; `id` está pendente, senão `409`; só então o Runner é chamado. Um `id` recusado não gera evento.
- **Concorrência:** mensagens e confirmações da mesma sessão rodam uma por vez, com a checagem de pendência dentro da trava. Sessões diferentes rodam em paralelo. A trava fica na memória, então a API sobe com um único processo.
- **Nova mensagem com pendência aberta:** é processada normalmente; a pendência continua na lista e só a rota de confirmações a responde.

#### Validation Rules — contrato das tools

Nenhuma tool recebe apartamento como argumento. Todas leem `tool_context.state["apartamento"]` (per regra-e-regra/TD-09).

| Tool | Agente | Argumentos | Confirmação |
|------|--------|------------|-------------|
| `listar_areas` | `reservas` | — | não |
| `consultar_disponibilidade` | `reservas` | `area`, `data` | não |
| `listar_minhas_reservas` | `reservas` | — | não |
| `reservar_area` | `reservas` | `area`, `data` | quando `taxa > 0` |
| `cancelar_reserva` | `reservas` | `area`, `data` | não |
| `listar_meus_visitantes` | `visitantes` | — | não |
| `autorizar_visitante` | `visitantes` | `nome`, `data` | sempre |
| `ler_capitulo` | `regulamento` | `numero` (1 a 14) | não |

- **Data:** precisa casar com `^\d{4}-\d{2}-\d{2}$` e existir no calendário. `date.fromisoformat` sozinho não basta, porque também aceita `20300420`.
- **`consultar_disponibilidade`:** devolve só `livre` ou `ocupada`, nunca o apartamento nem o código.
- **`require_confirmation` de `reservar_area`:** depende só da taxa da área. Não pode dispensar a confirmação porque a data está ocupada: se ela vagasse antes da gravação, a cobrança sairia sem confirmação. Argumento inválido dispensa a confirmação, e a tool o recusa sem gravar.
- **Segunda barreira:** `reservar_area` com taxa e `autorizar_visitante` só gravam se `tool_context.tool_confirmation.confirmed` for verdadeiro. Senão, devolvem `nao_confirmada`.
- **`regulamento`:** acionado pelo principal como `AgentTool` (per regra-e-regra/TD-05). O índice de capítulos vai só na instrução dele; o texto, só no retorno de `ler_capitulo`, dentro da sessão descartada.

### Authorization Matrix

O apartamento da sessão representa o morador autenticado. Não há autenticação nas rotas, por definição do enunciado.

| Operação | Apartamento da sessão | Outro apartamento |
|----------|-----------------------|-------------------|
| Listar reservas ou visitantes pela conversa | ✓ | ✗ — não há como informar outro apartamento |
| Consultar se uma data está livre | ✓ | só `livre` ou `ocupada` |
| Reservar área | ✓ | ✗ |
| Cancelar reserva | ✓ | ✗ — `reserva_nao_encontrada` |
| Autorizar visitante | ✓ | ✗ |
| Responder confirmação | só as pendentes da própria sessão | ✗ — `409` |
| `GET /apartamentos/{numero}/...` | ✓ | ✓ — rota de verificação, aberta por contrato |

### Error Catalog

Formato do FastAPI (per regra-e-regra/TD-10): `{"detail": "<texto>"}`. No `422` gerado pela validação do corpo, `detail` é a lista padrão do FastAPI.

| HTTP | Trigger | detail |
|------|---------|--------|
| 404 | `session_id` inexistente | `Sessão não encontrada.` |
| 409 | `id` inexistente, já respondido ou de outra sessão | `Não existe confirmação pendente com esse id nesta sessão.` |
| 422 | corpo inválido | lista padrão do FastAPI |
| 422 | apartamento inexistente em `POST /sessoes` | `Apartamento não encontrado.` |
| 503 | falha ou cota esgotada do Gemini, sem resultado de tool de ação nesta execução | `O assistente está indisponível no momento. Tente novamente.` |

**Falha do modelo** é qualquer um destes casos:

- exceção `google.genai.errors.APIError`;
- erro de rede ou timeout na chamada ao Gemini, que chega como exceção do cliente HTTP (`ConnectError`, `ReadTimeout`) e não é `APIError`;
- evento com `error_code`;
- falha do modelo dentro do `regulamento`: o `AgentTool` entrega a mensagem de erro ao principal como se fosse resposta, sem `error_code` nos eventos da sessão, então o especialista precisa propagar a falha;
- execução que termina sem texto e sem pendência aberta por ela.

Todas vão para o log, sem a chave de API nem o conteúdo da conversa. Exceção de código próprio não é falha do modelo e não pode ser mascarada como `503`.

#### Resultados das tools de ação

Recusa de negócio responde `200`. Se o modelo falhar depois de uma tool de ação devolver resultado, `resposta` recebe o texto fixo abaixo, um por resultado, na ordem.

| Tool | status | Texto fixo |
|------|--------|------------|
| `reservar_area` | `reservada` | `Reserva confirmada: {area} em {data}, código {codigo}.` |
| `reservar_area` | `data_ocupada` | `A data {data} já está ocupada para {area}. Nada foi reservado.` |
| `cancelar_reserva` | `cancelada` | `Reserva cancelada: {area} em {data}.` |
| `cancelar_reserva` | `reserva_nao_encontrada` | `Você não tem reserva ativa de {area} em {data}. Nada foi cancelado.` |
| `autorizar_visitante` | `autorizado` | `Visitante autorizado: {nome} em {data}.` |
| qualquer | `dados_invalidos` | `Não foi possível concluir o pedido: {motivo}. Nada foi gravado.` |
| `reservar_area`, `autorizar_visitante` | `nao_confirmada` | `Pedido não confirmado. Nada foi gravado.` |
| `reservar_area`, `autorizar_visitante` | negada: a rota recebeu `confirmado: false` | `Pedido não confirmado. Nada foi gravado.` |

A negativa é reconhecida pelo `confirmado: false` recebido, não pelo campo `error`: o ADK usa o mesmo campo no pedido que ainda aguarda confirmação e em argumento ausente. Retorno só com `error`, fora da negativa, não conta como resultado. Nenhum resultado traz código ou apartamento de terceiros.

---

## Dependency Map

```
SI-01.1 (root)
└── SI-01.2 — depends on SI-01.1 (projeto e caminhos)
    ├── SI-01.3 — depends on SI-01.2 (tabelas e conexão)
    │   └── SI-01.5 — depends on SI-01.3 (operações de reserva)
    └── SI-01.4 — depends on SI-01.2 (tabelas e conexão)
        └── SI-01.6 — depends on SI-01.4 + SI-01.5 (operações de visitantes e tools/comum.py)
            └── SI-01.7 — depends on SI-01.5 + SI-01.6 (tools dos especialistas)
                └── SI-01.8 — depends on SI-01.7 (agentes e modelo falso)
                    └── SI-01.9 — depends on SI-01.8 (pendências)
                        ├── SI-01.10 — depends on SI-01.9 (execução)
                        └── SI-01.11 — depends on SI-01.2 + SI-01.9 (banco e execução)
                            └── SI-01.12 — depends on SI-01.10 + SI-01.11 (falha do modelo e aplicação)
                                ├── SI-01.13 — depends on SI-01.7 + SI-01.10 + SI-01.12 (agentes, FalhaDoModelo e rota de mensagens)
                                ├── SI-01.14 — depends on SI-01.12 (rotas de conversa)
                                └── SI-01.15 — depends on SI-01.12 (rotas de conversa)
                                    └── SI-01.16 — depends on SI-01.13 + SI-01.14 + SI-01.15 (garantias provadas)
                                        └── SI-01.17 — depends on SI-01.16 (fluxo do avaliador)
```

---

## Deliverables

- [x] SI-01.1 — Infra: preparar o projeto
- [x] SI-01.2 — Criar o banco do domínio e a restauração
- [x] SI-01.3 — Gravar reservas com exclusividade
- [x] SI-01.4 — Gravar autorizações de visitantes
- [x] SI-01.5 — Expor as tools de reservas
- [x] SI-01.6 — Expor as tools de visitantes
- [x] SI-01.7 — Montar o agente principal e os especialistas
- [x] SI-01.8 — Calcular as confirmações pendentes
- [x] SI-01.9 — Executar mensagens e aprovações
- [x] SI-01.10 — Tratar a falha do modelo
- [x] SI-01.11 — Subir a API com sessões e verificação
- [x] SI-01.12 — Expor mensagens e confirmações
- [x] SI-01.13 — Consultar o regulamento sob demanda
- [x] SI-01.14 — Provar isolamento e disputa pela API
- [x] SI-01.15 — Provar a continuidade após o reinício
- [x] SI-01.16 — Automatizar o fluxo do avaliador com o Gemini
- [x] SI-01.17 — Documentar e conferir em clone limpo

**Full test suites** _(da raiz do repositório, onde fica o `pyproject.toml`)_:

- [x] Backend tests pass (`uv run pytest`)
- [x] Fluxo do avaliador com o Gemini real passa (`uv run --env-file .env python scripts/avaliador.py`)
- [x] Type/compilation checks pass (`uv run python -m compileall -q aurora scripts tests`)
