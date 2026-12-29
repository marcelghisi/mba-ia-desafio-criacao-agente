---
scope_type: phase
related_phases: [1]
status: decided
date: 2026-12-28
scope_description: "Agentes, confirmação pela API, armazenamento, regulamento, versões e testes do assistente do Residencial Aurora"
---

# Technical Decisions — Regra é regra

_Subprojects in scope:_

- `aurora/` — pacote Python com API, agentes, tools e acesso aos dados. Todas as decisões abaixo são dele. Não há frontend: o enunciado exclui interface visual.

## Evidência: teste descartável

Rodado em 2026-12-28, fora do repositório, com **modelo falso** e sessão em SQLite. O pedido e a aprovação rodaram em processos diferentes. Prova o mecanismo do ADK, **não** o comportamento do Gemini.

Topologias: **livre** (`sub_agents` com transferência padrão), **isolada** (`sub_agents` com `disallow_transfer_to_parent` e `disallow_transfer_to_peers`), **single_turn** (`sub_agents` com `mode="single_turn"`) e **AgentTool**. A coluna "Retomada" é `ResumabilityConfig(is_resumable=...)`.

| ADK | Topologia | Retomada | Aprovar uma pendência | Duas pendências do mesmo especialista | Pendências de dois especialistas, aprovando a mais antiga |
|---|---|---|---|---|---|
| 2.17.1 | livre | não / sim | executa 1 vez | as duas executam | executa |
| 2.17.1 | isolada | não / sim | executa 1 vez | as duas executam | executa |
| 2.17.1 | single_turn | não / sim | executa 1 vez | **a segunda aprovação não executa, sem erro** | executa (mensagens separadas) |
| 2.17.1 | AgentTool | não / sim | **a pendência nunca chega à sessão** | — | — |
| 2.9.1 | livre | não | executa 1 vez | as duas executam | **não executa, sem erro** |
| 2.9.1 | livre | sim | executa 1 vez | as duas executam | executa |
| 2.9.1 | isolada | não / sim | **não executa, sem erro** | falha | **não executa, sem erro** |
| 2.2.0 | livre | não / sim | executa 1 vez | as duas executam | **erro: tool não encontrada** |
| 2.2.0 | isolada, single_turn | não / sim | **não executa, sem erro** | falha | falha |

Outros resultados:

- **Negar:** nenhuma combinação executou a tool.
- **Mensagem nova com pendência aberta:** não executou a ação pendente. Na 2.17.1 (livre, isolada e single_turn), a pendência ainda pôde ser aprovada depois.
- **`id` inexistente:** o Runner lança `ValueError`. Sem tratamento na API, vira erro de servidor.
- **`id` já respondido, reenviado direto ao Runner:** na 2.17.1 não executou de novo. Nas 2.9.1 e 2.2.0, na topologia livre, **executou a tool outra vez**.
- **Duas respostas simultâneas na mesma sessão:** `StaleSessionError` em uma delas. Na 2.17.1, com pendências diferentes, só uma das ações executou.
- **Disputa entre duas sessões pela mesma data:** as duas tools executaram e o índice único deixou uma só reserva; a outra recebeu recusa normal.
- **Serviço de sessão:** na 2.17.1, `SqliteSessionService` e `DatabaseSessionService` (SQLite) deram os mesmos resultados, embora a [página de confirmação](https://adk.dev/tools-custom/confirmation/) liste o segundo como não suportado.
- **Transferência livre:** um modelo falso que devolvia a conversa entre especialistas entrou em laço até o limite de 500 chamadas do ADK.
- **Regulamento, no pior caso (leitura do texto inteiro):** com `AgentTool`, nenhum capítulo foi para os eventos. Com `single_turn` ou transferência, os 14 foram.
- **Combinação recomendada completa** (2.17.1, especialistas isolados, regulamento por `AgentTool`): pergunta ao regulamento com duas pendências abertas, reinício e aprovação fora de ordem. Cada ação executou uma vez, com e sem retomada.
- **Id da chamada da tool** (2.17.1, especialista isolado, com e sem retomada, id gerado pelo ADK ou fornecido pelo modelo): a execução aprovada recebeu o mesmo `function_call_id` do pedido, inclusive com duas pendências fora de ordem e com duas chamadas na mesma resposta. O id da confirmação é outro.
- **Queda do processo logo após a tool gravar:** ao reenviar a aprovação ao Runner, a tool executou de novo, com o mesmo id. Sem restrição única, ficaram duas linhas.
- **Função de `require_confirmation`:** rodou uma vez no pedido e três na aprovação. Deve apenas ler.

**Não testados** (propostos na TD-03 e na TD-04, a verificar na implementação):

- índice único parcial: a disputa acima usou um índice único comum;
- restrição única em `(sessao_id, chamada_id)` barrando a gravação repetida: só a permanência do id foi testada;
- ids de chamada enviados pelo Gemini real;
- WAL com `busy_timeout`;
- verificação da versão do esquema na subida;
- restauração com a API no ar.

---

## TD-01: Topologia dos agentes e acionamento dos especialistas

**Scope:** Backend

**Capability:** Agente principal que distribui o trabalho entre pelo menos dois especialistas

**Context:** A topologia define quem recebe a resposta de uma confirmação. Escolha errada produz a falha silenciosa descrita nas dicas do enunciado. Os especialistas propostos são `reservas`, `visitantes` e `regulamento`; o acionamento deste último é a TD-05. Depende da TD-06.

**Options:**

### Option A: `sub_agents` isolados
- O principal transfere para `reservas` ou `visitantes`, que não podem transferir para o pai nem entre si. A mensagem seguinte volta a entrar pelo principal.
- **Pros:** na 2.17.1 passou em todos os cenários; sem laço de transferências; cada especialista só enxerga as próprias tools; roteamento previsível a cada mensagem.
- **Cons:** falha em silêncio nas versões 2.2.0 e 2.9.1, então depende da versão fixada; um pedido que mistura reserva e visitante numa só mensagem é atendido em parte; toda mensagem gasta uma chamada do principal.

### Option B: `sub_agents` com transferência livre
- Padrão do ADK. O especialista pode devolver ao principal ou passar a outro, e continua dono da conversa na mensagem seguinte.
- **Pros:** na 2.17.1 também passou em tudo; a mais tolerante a versões antigas; permite encadear especialistas numa mensagem.
- **Cons:** o laço entre especialistas é possível; o agente que atende a próxima mensagem depende da anterior, e uma pergunta ao regulamento pode começar em `reservas`.

### Option C: `sub_agents` com `mode="single_turn"`
- O ADK expõe cada especialista como tool do principal, que recebe o resultado e responde.
- **Pros:** o principal pode acionar dois especialistas na mesma mensagem; é o formato que o ADK sugere no lugar de `AgentTool`.
- **Cons:** perdeu em silêncio a segunda de duas confirmações abertas pela mesma chamada do especialista.

### Option D: `AgentTool` para todos
- Cada especialista roda numa sessão em memória descartada ao final.
- **Pros:** isola os eventos internos.
- **Cons:** a confirmação não chega à sessão, o que inviabiliza a Garantia 1. Serviria só com um mecanismo próprio de confirmação (TD-02, opção C).

**Recommendation:** Option A — na 2.17.1 ela e a B passaram em todos os cenários; a A elimina o laço e faz toda mensagem começar no mesmo agente. Perde-se o encadeamento de especialistas na mesma mensagem, que nenhum passo do avaliador exige. Se a TD-06 ficar numa versão antiga, a escolha passa a ser a B.

**Decision:** A — `sub_agents` isolados

---

## TD-02: Mecanismo de confirmação e retomada pela API

**Scope:** Backend

**Capability:** Transversal — covers: "Confirmação obrigatória para reserva com taxa e autorização de visitante, pendente até a resposta pela API, executada uma única vez quando aprovada e sem efeito quando negada"; "API com as rotas de sessões, mensagens, confirmações, eventos e verificação, seguindo caminhos, campos, formatos e códigos de status do enunciado"

**Context:** A rota de confirmações precisa listar o que está pendente, recusar com `409` o que não está e retomar a execução. O teste mostrou que essa checagem não pode ficar com o Runner: `id` desconhecido vira exceção e, em versões antigas, `id` repetido executa de novo.

Em qualquer opção, dois pontos valem: a API confere a pendência **antes** de retomar, e as execuções de uma mesma sessão são serializadas, porque o ADK recusa escrita concorrente nela.

**Options:**

### Option A: Confirmação nativa, sem `ResumabilityConfig`
- `FunctionTool(require_confirmation=...)`: função que consulta a taxa em reservas, sempre ligada em visitantes. As pendências são calculadas dos eventos gravados: pedidos `adk_request_confirmation` sem resposta. A API devolve um `FunctionResponse` com o mesmo `id`.
- **Pros:** os argumentos executados são os gravados no pedido, não os que o modelo repetir; sobrevive ao reinício sem tabela extra; menos eventos por sessão.
- **Cons:** depende do formato dos eventos do ADK. Se o processo cair durante a aprovação, a pendência já consta como respondida, e reenviar o mesmo `id` recebe `409`. Há dois casos:
  - **antes de a tool gravar:** nada foi feito, e o morador precisa pedir de novo;
  - **depois de a tool gravar:** a ação vale, mas a conversa não registra o resultado. Um novo pedido da mesma reserva é recusado por data ocupada, pela reserva do próprio morador; um novo pedido do mesmo visitante, se aprovado, grava uma segunda autorização. Consultar as reservas ou os visitantes mostra o que foi gravado.

### Option B: Confirmação nativa, com `ResumabilityConfig(is_resumable=True)`
- Igual à A, mas a execução pausada é retomada como a mesma invocação.
- **Pros:** torna a topologia livre viável na 2.9.1; é o caminho do ADK para retomar execuções interrompidas.
- **Cons:** na 2.17.1 não mudou nenhum resultado das topologias livre e isolada; grava mais eventos (35 contra 28 no mesmo fluxo); o ADK só garante execução "ao menos uma vez" na retomada.

### Option C: Pendência própria no banco, fora do ADK
- A tool grava uma linha de pendência e termina. A rota de confirmações executa a ação direto, sem o Runner.
- **Pros:** resposta e gravação na mesma transação, com a garantia mais forte de execução única; não depende do roteamento do ADK.
- **Cons:** abandona o recurso que o enunciado pede para explorar; exige avisar a conversa do resultado por conta própria; mais código.

**Recommendation:** Option A — passou em todos os cenários com a TD-01 A e a TD-06 A, sem estado extra. A opção B só acrescenta eventos nessa versão. O custo é a janela de queda do processo durante a aprovação: a ação pode se perder ou ficar gravada sem aviso na conversa, mas nada é gravado sem confirmação.

**Decision:** A — confirmação nativa, sem `ResumabilityConfig`

---

## TD-03: Armazenamento dos dados do condomínio e das sessões

**Scope:** Backend

**Capability:** Transversal — covers: "Dados do condomínio carregados de `dados/` sem alterar os arquivos, com mudanças persistidas e um comando que restaura reservas e visitantes ao estado inicial"; "Conversas, eventos, confirmações pendentes e dados do condomínio preservados após o reinício da API"

**Context:** Dados e sessões precisam sobreviver ao reinício, e o avaliador monta tudo num clone limpo. A escolha condiciona a TD-04.

**Options:**

### Option A: SQLite em dois arquivos, sessões com `SqliteSessionService`
- **Arquivos:** `var/aurora.db` guarda o domínio e é acessado por código próprio. `var/sessoes.db` guarda as sessões, e só o ADK mexe no esquema dele. `var/` fica fora do Git.
- **Esquema:** um `schema.sql`, com a versão gravada em `PRAGMA user_version`. Sem Alembic, que só vale a pena com dados não descartáveis ou PostgreSQL.
- **Subida:** com banco novo, a API cria as tabelas e carrega `dados/`. Com versão diferente da esperada, a API não sobe e orienta a rodar a restauração.
- **Restauração:** recria as tabelas do domínio e recarrega `dados/` numa única transação, sem apagar o arquivo nem as sessões. Também funciona sem banco, porque o avaliador restaura antes de subir a API.
- **Acesso:** uma conexão e uma transação curta por operação, com WAL e `busy_timeout`.
- **Pros:** nenhum serviço externo; a restauração não toca nas sessões; os esquemas não se misturam; a persistência das sessões foi testada com reinício.
- **Cons:** um escritor por vez em cada arquivo, suficiente para esta carga; sem transação única entre conversa e reserva; mudar o esquema descarta os dados do domínio; depois de restaurar, conversas antigas podem citar reservas que não existem mais.

### Option B: SQLite, sessões com `DatabaseSessionService`
- Mesmo desenho, com o serviço baseado em SQLAlchemy.
- **Pros:** trocar para PostgreSQL depois muda só a URL.
- **Cons:** exige o extra `google-adk[db]`; a página de confirmação do ADK o lista como não suportado, embora tenha passado no teste.

### Option C: PostgreSQL em container
- Dados e sessões num banco com servidor, via `DatabaseSessionService`.
- **Pros:** escrita concorrente de verdade; mais próximo de produção.
- **Cons:** exige Docker e um comando a mais do avaliador; não testado aqui; mesma ressalva da documentação.

**Recommendation:** Option A — atende às garantias com o mínimo de passos no clone limpo. A e B tiveram os mesmos resultados; a A evita a dependência extra e a ressalva da documentação. WAL, versão do esquema e restauração com a API no ar ainda não foram testados.

**Decision:** A — SQLite em dois arquivos, sessões com `SqliteSessionService`

---

## TD-04: Exclusividade da reserva e código que nunca se repete

**Scope:** Backend

**Capability:** Exclusividade de uma reserva ativa por área e data garantida no instante da gravação, com recusa normal para quem perde a disputa e código de reserva que nunca se repete

**Context:** Duas aprovações podem chegar juntas. Conferir antes de gravar não basta, e o cancelamento precisa liberar a data sem liberar o código. Depende da TD-03.

**Options:**

### Option A: Índice único parcial, com cancelamento lógico
- **Cancelamento:** preenche `cancelada_em` em vez de apagar a linha.
- **Exclusividade:** índice único em `(area, data)` onde `cancelada_em` é nulo. A violação vira recusa normal.
- **Código:** `codigo` é a chave primária e é gerado aleatoriamente. Se colidir, a tool gera outro.
- **Gravação repetida:** `reservas` e `visitantes` guardam `sessao_id` e `chamada_id`, com índice único no par. `chamada_id` é o id da chamada da tool no ADK (`tool_context.function_call_id`), não o id da confirmação. Se a mesma chamada executar de novo, nada é gravado e a tool devolve o registro existente. O par inclui a sessão porque o ADK preserva o id vindo do modelo: se ele se repetisse em outra sessão, a tool poderia devolver o registro de outro apartamento. Nas linhas vindas de `dados/`, os dois campos ficam nulos.
- **Pros:** o banco garante as regras para qualquer caminho de escrita; o código cancelado continua ocupado; funciona em SQLite e PostgreSQL.
- **Cons:** toda leitura precisa filtrar as canceladas; a tool precisa distinguir qual restrição foi violada, pois cada uma pede uma resposta; a restauração apaga o histórico de códigos, e daí em diante só o sorteio evita repetir um código antigo.

### Option B: Índice único comum, com histórico de códigos
- Cancelar apaga a reserva e guarda o código em outra tabela.
- **Pros:** a tabela de reservas só tem linhas ativas.
- **Cons:** duas tabelas a manter coerentes; perde-se o registro do cancelamento.

### Option C: Transação que trava, confere e grava
- `BEGIN IMMEDIATE`, consulta e gravação na mesma transação.
- **Pros:** permite regras mais ricas que um índice.
- **Cons:** só protege quem passa por esse código; mais difícil de demonstrar ao avaliador.

**Recommendation:** Option A — a regra vira propriedade do banco no instante da gravação, exatamente o que a Garantia 5 pede, e o código único sai da mesma tabela. O par `(sessao_id, chamada_id)` é uma segunda barreira, além da checagem de pendência da TD-02. O teste confirmou que o id se mantém após a aprovação; o índice parcial e a restrição única do par ainda não foram testados.

**Decision:** A — índice único parcial, com cancelamento lógico

---

## TD-05: Consulta ao regulamento sem levar outros capítulos para os eventos

**Scope:** Backend

**Capability:** Regulamento consultado sob demanda, sem trechos de capítulos de outros assuntos nos eventos da sessão e sem o texto nas instruções do agente principal

**Context:** O regulamento tem 14 capítulos e cerca de 44 KB. Tudo que uma tool devolve na sessão principal fica nos eventos e acompanha as mensagens seguintes.

**Options:**

### Option A: Especialista por `AgentTool`, com tool que lê um capítulo
- O principal chama `regulamento` como tool. O especialista vê o índice de capítulos, lê os que precisar e responde. A leitura fica na sessão descartada; só a pergunta e a resposta vão para a sessão.
- **Pros:** abrir o capítulo errado não contamina a sessão; pode consultar mais de um capítulo, e o regulamento tem remissões entre eles; no teste, nenhum capítulo vazou nem no pior caso.
- **Cons:** uma chamada a mais ao modelo; o ADK desaconselha o uso direto de `AgentTool`; a resposta final ainda pode citar mais do que o necessário; a leitura do capítulo não aparece nos eventos.

### Option B: Tool que devolve um capítulo na sessão principal
- Um agente da sessão chama `ler_capitulo(numero)`, e o texto fica nos eventos.
- **Pros:** mais simples e visível na auditoria.
- **Cons:** se o modelo abrir o capítulo errado, o texto fica na sessão para sempre. A garantia passa a depender da escolha do modelo.

### Option C: Busca por palavras que devolve só artigos relevantes
- Uma tool em código seleciona os artigos por termos da pergunta.
- **Pros:** respostas curtas, sem chamada extra.
- **Cons:** palavras comuns como "domingo" e "horário" aparecem em vários capítulos, e um falso positivo já viola a garantia.

**Recommendation:** Option A — é a única em que o erro do modelo ao escolher o capítulo não chega à sessão. A limitação de `AgentTool` com confirmações não se aplica, porque este especialista só lê.

**Decision:** A — especialista por `AgentTool`, com tool que lê um capítulo

---

## TD-06: Versão exata do ADK

**Scope:** Backend

**Capability:** Execução reproduzível a partir de um clone limpo, com versões fixadas, `.env.example`, fluxo do avaliador aprovado e README com Arquitetura, Garantias e Como rodar

**Context:** O enunciado exige a série 2, da 2.2.0 em diante, com versão exata. O teste mostrou que ela muda o resultado da confirmação.

**Options:**

### Option A: 2.17.1
- Versão mais recente no PyPI, publicada em 2026-12-17.
- **Pros:** a única das testadas em que as topologias livre e isolada passaram em tudo; não reexecuta confirmação já respondida.
- **Cons:** 11 dias de uso público; distante da versão das aulas, então alguns exemplos do curso podem diferir.

### Option B: 2.9.1
- Uma das versões citadas nas dicas do enunciado.
- **Pros:** exercitada pelos autores do desafio.
- **Cons:** só passou com transferência livre e retomada ligada; reexecuta resposta repetida se a API não barrar.

### Option C: 2.2.0
- A versão do curso.
- **Pros:** igual às aulas.
- **Cons:** nenhuma topologia testada permitiu aprovar a pendência mais antiga quando havia outra de um segundo especialista.

**Recommendation:** Option A — é onde o mecanismo da Garantia 1 se mostrou mais sólido. Condiciona a TD-01 e a TD-02: trocar de versão exige repetir o teste.

**Decision:** A — 2.17.1
**Libraries:** google-adk

---

## TD-07: Modelo Gemini de cada agente

**Scope:** Backend

**Capability:** Transversal — covers: "Agente principal que distribui o trabalho entre pelo menos dois especialistas"; "Execução reproduzível a partir de um clone limpo, com versões fixadas, `.env.example`, fluxo do avaliador aprovado e README com Arquitetura, Garantias e Como rodar"

**Context:** As garantias estão no código, mas o avaliador também precisa que o modelo chame a tool certa. Os dois modelos abaixo são estáveis, têm suporte a chamada de função e não têm data de desligamento anunciada ([modelos](https://ai.google.dev/gemini-api/docs/models), [desligamentos](https://ai.google.dev/gemini-api/docs/deprecations)). Preços por milhão de tokens, conforme a [página de preços](https://ai.google.dev/gemini-api/docs/pricing) em 2026-12-28; ambos têm camada gratuita. A documentação não informa os limites gratuitos desses modelos: é preciso vê-los no projeto, no Google AI Studio.

| Modelo | Entrada | Saída |
|---|---|---|
| `gemini-3.8-flash` | US$ 0,75 (US$ 1,50 a partir de 2027-01-01) | US$ 3,75 (US$ 7,50 a partir de 2027-01-01) |
| `gemini-3.5-flash-lite` | US$ 0,30 | US$ 2,50 |

**Options:**

### Option A: Misto
- `gemini-3.8-flash` no principal, em `reservas` e em `visitantes`; `gemini-3.5-flash-lite` em `regulamento`.
- **Pros:** o modelo mais capaz fica onde há roteamento e ações; o Lite é descrito pelo Google como adequado a subagentes e leitura de documentos.
- **Cons:** dois modelos para acompanhar em cota e desligamento.

### Option B: `gemini-3.8-flash` em todos
- **Pros:** um só comportamento para avaliar.
- **Cons:** paga mais pela leitura do regulamento; toda a cota sai do mesmo modelo.

### Option C: `gemini-3.5-flash-lite` em todos
- **Pros:** o mais barato.
- **Cons:** maior risco de errar roteamento ou responder sem chamar a tool, o que reprova passos mesmo com as garantias de pé.

**Recommendation:** Option A — equilíbrio entre custo e risco, por descrição oficial e não por medição. Nenhum modelo real foi testado; confirme com o fluxo do avaliador antes de fechar a entrega.

**Decision:** A — misto: `gemini-3.8-flash` no principal, em `reservas` e em `visitantes`; `gemini-3.5-flash-lite` em `regulamento`

---

## TD-08: Estratégia de testes

**Scope:** Backend

**Capability:** Transversal — covers: "Confirmação obrigatória para reserva com taxa e autorização de visitante, pendente até a resposta pela API, executada uma única vez quando aprovada e sem efeito quando negada"; "Conversas, eventos, confirmações pendentes e dados do condomínio preservados após o reinício da API"; "Execução reproduzível a partir de um clone limpo, com versões fixadas, `.env.example`, fluxo do avaliador aprovado e README com Arquitetura, Garantias e Como rodar"

**Context:** O enunciado não exige testes automatizados; aqui eles são escolha nossa. O modelo falso prova o mecanismo e o real prova a conversa. Um não substitui o outro.

**Options:**

### Option A: Duas camadas
- `pytest` com modelo falso roteirizado, sem chave, cobrindo tools, API, reinício e disputa. Um script à parte executa os passos 1 a 14 do avaliador contra a API real, com Gemini.
- **Pros:** a suíte é rápida, gratuita e determinística; o script gera a evidência da entrega.
- **Cons:** o modelo falso precisa acompanhar mudanças de topologia; o script consome cota.

### Option B: Só o fluxo real, por script
- **Pros:** testa o que o avaliador testa.
- **Cons:** lento, sujeito à variação do modelo e à cota; não força os casos raros.

### Option C: Respostas reais do Gemini gravadas e reproduzidas
- **Pros:** realismo sem custo a cada execução.
- **Cons:** as gravações envelhecem a cada ajuste de prompt ou tool.

**Recommendation:** Option A — as garantias são determinísticas e merecem teste determinístico; o fluxo real, repetido algumas vezes, cobre o que varia.

**Decision:** A — duas camadas: `pytest` com modelo falso e script do fluxo real
**Libraries:** pytest

---

## TD-09: Onde o apartamento da sessão fica guardado

**Scope:** Backend

**Capability:** Tools de reservas e visitantes que usam o apartamento da sessão e nunca expõem dados de outro apartamento, nem ao informar que uma data está ocupada

**Context:** O valor é escrito na criação da sessão e lido por todas as tools e pela API. As rotas recebem só o `session_id`, mas o ADK também pede um `user_id` para localizar a sessão. Em qualquer opção, nenhuma tool declara apartamento como argumento.

**Options:**

### Option A: `state` da sessão, com `user_id` fixo
- `state["apartamento"]` é gravado na criação, e as tools leem do `tool_context`.
- **Pros:** é o conceito visto no curso; a API acha a sessão só pelo `session_id`; persiste com ela.
- **Cons:** o `state` é tecnicamente gravável, então nenhuma tool nem `output_key` pode usar essa chave.

### Option B: `user_id` igual ao apartamento
- As tools leem o `user_id` da sessão, que não muda.
- **Pros:** imutável por construção.
- **Cons:** a API precisa de um mapa persistente de `session_id` para apartamento.

**Recommendation:** Option A — nada na aplicação dá ao modelo um caminho para escrever no `state`, e evita uma tabela extra. A B é um pouco mais rígida, ao custo desse mapa.

**Decision:** A — `state` da sessão, com `user_id` fixo

---

## TD-10: Respostas de erro da API

**Scope:** Backend

**Capability:** API com as rotas de sessões, mensagens, confirmações, eventos e verificação, seguindo caminhos, campos, formatos e códigos de status do enunciado

**Context:** O enunciado fixa o `404` de sessão e o `409` de confirmação, mas não o corpo deles, nem o que devolver para requisição inválida ou falha do Gemini. Em qualquer opção, a recusa de negócio continua `200` com texto normal, e nenhum erro expõe a mensagem interna do modelo. Depende da TD-02.

Teste descartável em 2026-12-28 (ADK 2.17.1, modelo falso, especialista isolado, FastAPI 0.169.1):

- **Falha antes de qualquer tool:** nada foi gravado no domínio, e reenviar a mensagem funcionou.
- **Falha depois de uma aprovação:** a tool executou uma vez e o resultado dela ficou nos eventos; só faltou o texto final. A pendência já consta como respondida, então reenviar a aprovação recebe `409`.
- **Forma da falha:** `429` e `503` do Gemini chegam como exceção. Outros erros chegam como evento com `error_code`, **sem exceção**: sem checagem, a API devolveria `200` com `resposta` vazia.
- **FastAPI:** `HTTPException` gera `{"detail": "..."}`, corpo inválido gera `422` com uma lista em `detail`, e exceção não tratada gera `500` em texto puro, não em JSON. O corpo é validado antes da rota: corpo inválido em sessão inexistente dá `422`, não `404`.

**Options:**

### Option A: Formato do FastAPI, e `200` quando a tool já produziu resultado
- `404`, `409` e `503` com `{"detail": "<texto>"}`, e o `422` padrão. Falha do modelo sem resultado de tool vira `503`. Se uma tool de ação já devolveu resultado nessa execução, a API responde `200` no formato normal, com `resposta` montada em código a partir dele. Vale para aprovação, reserva sem taxa e cancelamento.
- **Pros:** o morador sabe o que aconteceu mesmo sem o modelo; ninguém é levado a repetir uma ação concluída; quase nenhum código de formato, e o corpo já é o documentado pelo FastAPI.
- **Cons:** exige um texto fixo por resultado de tool; `detail` é texto em uns erros e lista no `422`; a falha do modelo fica invisível no status e precisa ir para o log.

### Option B: Formato do FastAPI, e `503` em toda falha do modelo
- Mesmos corpos da A, mas a falha é sempre `503`. Se uma tool já devolveu resultado, `detail` avisa que a ação pode ter sido concluída.
- **Pros:** regra única e mais simples; a falha aparece no status.
- **Cons:** um `503` sugere tentar de novo, e a nova tentativa recebe `409` ou "data ocupada" pela reserva do próprio morador; `confirmacoes_pendentes` não volta na resposta.

### Option C: Problem Details, com o comportamento da A
- Corpo `application/problem+json` com `type`, `title`, `status` e `detail` em todos os erros, conforme a [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457.html).
- **Pros:** formato padronizado e igual em todos os erros, inclusive no `422`.
- **Cons:** exige substituir os tratadores padrão do FastAPI; nenhum passo do avaliador lê o corpo dos erros, então o ganho não aparece na correção.

**Recommendation:** Option A — depois que a tool gravou, a resposta diz o que o código sabe, em vez de sugerir uma falha que não houve. O formato do FastAPI basta, porque o enunciado só confere os status. O custo é manter os textos fixos e tratar os dois tipos de falha do modelo, por exceção e por `error_code`. Cota esgotada também vira `503`, e não `429`, porque o limite é da nossa conta no Gemini, não do morador.

**Decision:** A — formato do FastAPI, e `200` quando a tool já produziu resultado
**Libraries:** fastapi

---

## Decisions Summary

| ID | Scope | Decision | Recommendation | Choice |
|----|-------|----------|---------------|--------|
| TD-01 | Backend | Topologia dos agentes | A: `sub_agents` isolados | A |
| TD-02 | Backend | Confirmação e retomada | A: nativa, sem `ResumabilityConfig` | A |
| TD-03 | Backend | Armazenamento | A: SQLite em dois arquivos, `SqliteSessionService` | A |
| TD-04 | Backend | Exclusividade da reserva | A: índice único parcial, cancelamento lógico | A |
| TD-05 | Backend | Consulta ao regulamento | A: especialista por `AgentTool` | A |
| TD-06 | Backend | Versão do ADK | A: 2.17.1 | A |
| TD-07 | Backend | Modelos Gemini | A: 3.8 Flash, com 3.5 Flash-Lite no regulamento | A |
| TD-08 | Backend | Testes | A: modelo falso + fluxo real por script | A |
| TD-09 | Backend | Apartamento da sessão | A: `state`, com `user_id` fixo | A |
| TD-10 | Backend | Respostas de erro da API | A: formato do FastAPI, `503` na falha do modelo, `200` se a tool já produziu resultado | A |
