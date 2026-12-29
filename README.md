# Assistente do Residencial Aurora

API em Python com um assistente construído com Google ADK. Pelo chat, o morador reserva áreas comuns, cancela as próprias reservas, autoriza visitantes e tira dúvidas sobre o regulamento. O modelo conduz a conversa; o código decide o que é permitido.

O enunciado do desafio está em [docs/ENUNCIADO.md](docs/ENUNCIADO.md).

## Arquitetura

```
morador ──> API (FastAPI) ──> Runner do ADK ──> principal
                                                 ├─ transfere ──> reservas ────┐
                                                 ├─ transfere ──> visitantes ──┼──> var/aurora.db
                                                 └─ AgentTool ──> regulamento ──> dados/regulamento.md
```

Os quatro agentes são montados em [`aurora/agentes.py`](aurora/agentes.py), e o modelo de cada um fica em [`aurora/config.py`](aurora/config.py).

| Agente | Responsabilidade | Como é acionado | Por quê |
|---|---|---|---|
| `principal` | Recebe toda mensagem e a encaminha. Só responde sozinho a saudações e a assuntos fora do condomínio. | É o agente raiz do `App`. | Um único ponto de entrada mantém o encaminhamento previsível. |
| `reservas` | Áreas, taxas, disponibilidade, reservas e cancelamentos. | Transferência (`sub_agents`). | Roda na sessão do morador, e por isso o pedido de confirmação chega à API. |
| `visitantes` | Autoriza e lista visitantes. | Transferência (`sub_agents`). | O mesmo motivo: liberar acesso exige confirmação. |
| `regulamento` | Lê o capítulo que trata da dúvida e responde. | `AgentTool`, chamado como tool pelo `principal`. | Roda em uma sessão descartada, e o texto lido não entra na conversa. Ele só lê, então não precisa de confirmação. |

`reservas` e `visitantes` não podem transferir para o principal nem entre si. Isso evita laços e faz toda mensagem nova começar pelo principal. Em troca, uma mensagem que mistura reserva e visitante tem só o primeiro pedido atendido.

A resposta de uma confirmação precisa voltar ao agente que a pediu, e isso varia com a versão do ADK. Por isso a versão está fixada em `google-adk==2.17.1`, em que essa combinação foi testada com as sessões em disco.

Os dados ficam em dois arquivos SQLite, sem serviço externo:

- `var/aurora.db`: reservas e visitantes, carregados de `dados/`, que nunca é alterado.
- `var/sessoes.db`: conversas e eventos, gravados pelo `SqliteSessionService` do ADK.

As alternativas avaliadas estão em [docs/decisions/technical-decisions-regra-e-regra.md](docs/decisions/technical-decisions-regra-e-regra.md).

## Garantias

### 1. Cobrança ou acesso só com confirmação

**O ADK para antes de executar a tool.** Em [`aurora/tools/reservas.py`](aurora/tools/reservas.py), `exige_confirmacao` consulta a taxa no banco. Em [`aurora/tools/visitantes.py`](aurora/tools/visitantes.py), a confirmação vale sempre:

```python
FunctionTool(reservar_area, require_confirmation=exige_confirmacao),
```

```python
FunctionTool(autorizar_visitante, require_confirmation=True),
```

**A tool confere de novo antes de gravar**, em `reservar_area` e em `autorizar_visitante`:

```python
if escolhida.taxa > 0 and not comum.foi_confirmada(tool_context):
```

**A rota só aceita um `id` pendente naquela sessão.** Em [`aurora/execucao.py`](aurora/execucao.py), `Atendimento.confirmar` confere e executa sob a mesma trava. Um `id` recusado vira `409` e não chega ao ADK:

```python
pendentes = confirmacoes.pendentes(await self.eventos(sessao_id))
if confirmacao_id not in {p.id for p in pendentes}:
    raise ConfirmacaoNaoPendente(confirmacao_id)
```

**Por que não depende do modelo:** a taxa vem do banco, e a aprovação vem da rota de confirmações. O que o morador escreve no chat chega como texto e não responde a nenhuma pendência.

### 2. Cada sessão pertence a um apartamento

O apartamento é gravado na criação da sessão, por `Atendimento.criar_sessao`, em [`aurora/execucao.py`](aurora/execucao.py). As tools só o obtêm por `apartamento_da_sessao`, em [`aurora/tools/comum.py`](aurora/tools/comum.py):

```python
return tool_context.state["apartamento"]
```

Em [`aurora/reservas.py`](aurora/reservas.py), `cancelar` e `listar_do_apartamento` filtram por esse apartamento, e `disponibilidade` devolve só `livre` ou `ocupada`. Cancelar a reserva de outro morador dá a mesma resposta que cancelar uma que não existe.

**Por que não depende do modelo:** nenhuma tool tem parâmetro de apartamento. O modelo não tem como pedir os dados do vizinho, mesmo que o morador o convença.

### 3. Nada se perde no reinício

As sessões são gravadas em disco, em [`aurora/execucao.py`](aurora/execucao.py):

```python
self._sessoes = SqliteSessionService(str(caminho))
```

As confirmações pendentes não ficam na memória: `pendentes`, em [`aurora/confirmacoes.py`](aurora/confirmacoes.py), as recalcula dos eventos gravados. Um pedido feito antes do reinício pode ser aprovado depois.

Na subida, `preparar`, em [`aurora/banco.py`](aurora/banco.py), só carrega `dados/` se o banco for novo:

```python
if versao == 0 and not _tabelas(conexao):
    _criar_e_carregar(conexao)
```

**Por que não depende do modelo:** quem grava são o ADK e o SQLite, a cada evento e a cada transação.

### 4. O regulamento é consultado, não carregado

Em [`aurora/agentes.py`](aurora/agentes.py), o principal recebe o especialista como tool:

```python
tools=[AgentTool(agent=especialista_do_regulamento)],
```

O especialista recebe só o índice de capítulos (`indice`, em [`aurora/regulamento.py`](aurora/regulamento.py)) e abre um capítulo por vez com `ler_capitulo`, em [`aurora/tools/regulamento.py`](aurora/tools/regulamento.py).

**Por que não depende do modelo:** a leitura acontece na sessão descartada do `AgentTool`. Mesmo que o modelo abra o capítulo errado, o texto lido não entra nos eventos do morador; entram só a pergunta e a resposta do especialista. As instruções do principal não contêm o regulamento.

**Limite:** a resposta do especialista é escrita pelo modelo. A instrução pede que ela seja curta e fique no assunto, mas o código não a filtra. O fluxo do avaliador confere, com o Gemini real, que nenhum trecho de outro capítulo aparece nos eventos.

### 5. Dois moradores, uma reserva

Um índice único em [`aurora/schema.sql`](aurora/schema.sql) impede duas reservas ativas para a mesma área e data:

```sql
CREATE UNIQUE INDEX reservas_ativa_por_area_e_data
    ON reservas (area, data) WHERE cancelada_em IS NULL;
```

Em [`aurora/reservas.py`](aurora/reservas.py), `reservar` grava sem consultar a agenda antes. Se o índice recusar, a tool devolve `data_ocupada`, e a API responde `200`:

```python
if _violou(erro, "area", "data"):
    return Resultado(DATA_OCUPADA)
```

O cancelamento preenche `cancelada_em` em vez de apagar a linha: a data fica livre, e o código da reserva cancelada continua ocupado.

**Por que não depende do modelo:** o banco decide no instante da gravação, qualquer que seja a ordem das conversas.

## Como rodar

### Pré-requisitos

- [uv](https://docs.astral.sh/uv/). Ele instala o Python 3.12 se for preciso.
- Uma chave do Gemini, criada no [Google AI Studio](https://aistudio.google.com/apikey).

Rode todos os comandos da raiz do repositório.

### 1. Configurar e instalar

```bash
cp .env.example .env
uv sync
```

Preencha o `.env`, que fica fora do Git:

| Variável | Conteúdo |
|---|---|
| `GOOGLE_API_KEY` | A sua chave do Google AI Studio |

### 2. Restaurar os dados iniciais

```bash
uv run python -m aurora.restaurar
```

Volta reservas e visitantes ao estado de `dados/`. As conversas são mantidas.

### 3. Subir a API

```bash
uv run --env-file .env uvicorn aurora.api:app --port 8000
```

A API responde em `http://localhost:8000`, e a documentação interativa fica em `http://localhost:8000/docs`. Para parar, use Ctrl+C; para voltar, repita o comando. Não use `--workers`: a trava que protege cada sessão fica na memória de um único processo.

Em outro terminal, confira os dados iniciais e abra uma sessão:

```bash
curl http://localhost:8000/apartamentos/101/reservas
curl -X POST http://localhost:8000/sessoes -H 'Content-Type: application/json' -d '{"apartamento": "101"}'
```

Se o Gemini falhar antes de qualquer ação, por exemplo por falta de cota, a API responde `503`, e a mensagem pode ser reenviada.

### 4. Testes

```bash
uv run pytest
```

Usam um modelo falso: não precisam de chave nem gastam cota. Provam o código, não o comportamento do Gemini.

### 5. Fluxo do avaliador

```bash
uv run python scripts/avaliador.py
```

Percorre os passos 1 a 14 do enunciado com o Gemini real e gasta cota da sua chave. Pare a API antes, porque o script sobe a própria na porta 8000. Ele usa bancos temporários, e o seu `var/` não muda. Para usar outra porta, defina `AVALIADOR_PORTA`.

### 6. Exemplo em um chat (opcional)

A entrega é só a API. Para testá-la conversando, ela foi ligada a um [Open WebUI](https://openwebui.com) local por uma ponte que fica fora deste repositório. Cada "Aurora" do seletor é um apartamento, com sessão própria na API, mesmo dentro do mesmo chat. As respostas são do Gemini real.

O 101 reserva o salão. A resposta abaixo só veio depois da aprovação em uma janela, que a ponte envia pela rota de confirmações:

![O apartamento 101 reserva o salão de festas para 20/04/2031 e recebe o código da reserva](docs/imagens/reserva.png)

Em seguida, o 102 pede a mesma data e só fica sabendo que ela está ocupada. O 301 tenta cancelar a reserva do 101 e não consegue. O 302 pergunta o horário da piscina, respondido com base no regulamento:

![O 102 encontra a data ocupada, o 301 não consegue cancelar a reserva do 101 e o 302 recebe o horário da piscina](docs/imagens/isolamento-e-regulamento.png)
