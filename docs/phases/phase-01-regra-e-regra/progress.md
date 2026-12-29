# phase-01-regra-e-regra — Progress

**Status:** in_progress
**SIs:** 17/17 completed

### SI-01.1 — Infra: preparar o projeto
- **Status:** completed
- **Tests:** no tests
- **Observations:**
  - Criado também `.python-version` (3.12), fora do plano: sem ele o `uv` pode escolher uma versão do Python mais nova, ainda não testada.
  - `uv sync` conferido em clone temporário com os arquivos desta SI copiados por cima, porque eles ainda não estão commitados.

### SI-01.2 — Criar o banco do domínio e a restauração
- **Status:** completed
- **Tests:** 21 passing
- **Observations:**
  - Criado também `tests/conftest.py`, fora da tabela de testes: isola os bancos num diretório temporário e remove as chaves do Gemini do ambiente.
  - A restauração apaga todas as tabelas de `var/aurora.db`, inclusive as que um esquema antigo tenha e o atual não.
  - Restauração testada com outra conexão aberta no banco; com a API no ar, fica para a SI-01.15.

### SI-01.3 — Gravar reservas com exclusividade
- **Status:** completed
- **Tests:** 14 passing
- **Observations:**
  - Teste de disputa (20 threads) repetido mais 10 vezes, sem falha intermitente.

### SI-01.4 — Gravar autorizações de visitantes
- **Status:** completed
- **Tests:** 9 passing
- **Observations:** none

### SI-01.5 — Expor as tools de reservas
- **Status:** completed
- **Tests:** 39 passing
- **Observations:**
  - Criado também `aurora/tools/__init__.py`; `tests/conftest.py` ganhou o contexto falso que as tools recebem nos testes.
  - Datas passadas são aceitas: o enunciado deixa essa regra fora do escopo.

### SI-01.6 — Expor as tools de visitantes
- **Status:** completed
- **Tests:** 13 passing
- **Observations:** none

### SI-01.7 — Montar o agente principal e os especialistas
- **Status:** completed
- **Tests:** 12 passing
- **Observations:**
  - O modelo pode inventar o nome de um agente em `transfer_to_agent`: o ADK levanta `ValueError`, que viraria `500` na API. Decidir o tratamento na SI-01.10.
  - O ADK avisa que o `App` transfere entre agentes sem `context_cache_config`. É só otimização de custo; nada foi configurado.

### SI-01.8 — Calcular as confirmações pendentes
- **Status:** completed
- **Tests:** 11 passing
- **Observations:**
  - O auxiliar `chamada` de `tests/modelo_falso.py` (SI-01.7) colidia com o argumento `nome` do visitante; o nome da tool passou a ser só posicional. `tests/test_agentes.py` rodou de novo: 12 passing.
  - `montar_resposta` não confere se o `id` está pendente; a rota de confirmações precisa conferir antes (SI-01.12).

### SI-01.9 — Executar mensagens e aprovações
- **Status:** completed
- **Tests:** 9 passing
- **Observations:**
  - O arquivo de testes rodou 6 vezes seguidas, sem falha intermitente.
  - A trava por sessão só vale dentro de um processo; a API não pode subir com vários workers.
  - Se o modelo falhar, a exceção ainda sobe sem tratamento; isso é da SI-01.10.

### SI-01.10 — Tratar a falha do modelo
- **Status:** completed
- **Tests:** 34 passing
- **Observations:**
  - Transferência para agente inexistente conta como falha do modelo; decisão do usuário, fora do catálogo de erros do plano. É reconhecida pelo destino nos eventos, não pelo texto do `ValueError`.
  - O ADK registrava no log a exceção do Gemini com o texto dela; um filtro em `aurora/falhas.py` tira esse detalhe em dois loggers do ADK 2.17.1. Conferir ao trocar de versão.
  - O ADK grava a mensagem da exceção como evento da sessão, então ela aparece na rota de eventos (SI-01.11).
  - `httpx` e `httpx2` são importados direto e chegam como dependências do `google-genai`; não estão no `pyproject.toml`.
  - `tests/test_execucao.py` rodou de novo: 9 passing.

### SI-01.11 — Subir a API com sessões e verificação
- **Status:** completed
- **Tests:** 21 passing
- **Observations:**
  - O diretório dos bancos é trocado por `AURORA_VAR_DIR`, não por parâmetro da fábrica; o modelo é parâmetro de `criar_app`.
  - Os testes comparam os visitantes iniciais com `dados/`, sem copiar nomes para o código.
  - A API também subiu com o `uvicorn` em banco temporário: `201`, `404` e `200` conferidos por `curl`.

### SI-01.12 — Expor mensagens e confirmações
- **Status:** completed
- **Tests:** 21 passing
- **Observations:**
  - Corpo inválido recebe `422` antes da checagem da sessão: em sessão inexistente, só o corpo válido chega ao `404`.
  - Espaços nas pontas de `texto` são removidos antes de chegar ao modelo.
  - `tests/test_api_sessoes.py` rodou de novo: 14 passing.

### SI-01.13 — Consultar o regulamento sob demanda
- **Status:** completed
- **Tests:** 21 passing
- **Observations:**
  - A resposta do especialista vai para os eventos: se o Gemini citar nela trecho de outro capítulo, o código não barra. Conferir com o modelo real na SI-01.16.
  - Resposta vazia dentro do `regulamento` também conta como falha do modelo.
  - `tests/test_agentes.py` foi atualizado: o principal agora vê a tool `regulamento`. Rodou de novo: 12 passing; `tests/test_falhas.py`: 34 passing.
  - O `AgentTool` do ADK 2.17.1 emite um aviso de depreciação interno (`plugins`), sem efeito aqui.

### SI-01.14 — Provar isolamento e disputa pela API
- **Status:** completed
- **Tests:** 15 passing
- **Observations:**
  - Nenhum defeito revelado: o código do assistente não mudou nesta SI.
  - O teste de disputa rodou 6 vezes seguidas, sem falha intermitente.
  - Na API, as tools rodam no mesmo laço de eventos, então as gravações tendem a sair uma após a outra; a disputa direta no banco, com 20 threads, está em `tests/test_disputa.py` (SI-01.3).
  - `Morador` foi movido de `tests/test_api_conversa.py` para `tests/morador.py`, e o modelo falso ganhou `eco`. `tests/test_api_conversa.py` rodou de novo: 21 passing.

### SI-01.15 — Provar a continuidade após o reinício
- **Status:** completed
- **Tests:** 7 passing
- **Observations:**
  - Nenhum defeito revelado: o código do assistente não mudou nesta SI.
  - O reinício foi testado com duas instâncias seguidas no mesmo processo de teste; parar com Ctrl+C e subir de novo o `uvicorn` fica para o fluxo do avaliador (SI-01.16).
  - `tests/test_restauracao_api.py` rodou 6 vezes seguidas, sem falha intermitente.
  - Um pedido pendente sobrevive à restauração e ainda pode ser aprovado, porque a restauração não toca nas sessões.

### SI-01.16 — Automatizar o fluxo do avaliador com o Gemini
- **Status:** completed
- **Tests:** no tests
- **Observations:**
  - Três execuções com o Gemini real, todas com os passos 1 a 14 aprovados: a primeira sozinha, as outras duas ao mesmo tempo, em portas diferentes (96 s e 104 s).
  - A falha no meio do fluxo foi simulada com uma chave falsa: passos 3 a 14 saíram como não executados, com código de saída 1. Cota esgotada de verdade não foi testada.
  - Com a porta 8000 ocupada, o script terminou com erro e nenhuma requisição chegou ao programa que a usava.
  - Ao fim das execuções, as portas ficaram livres e o `var/` do repositório não foi criado.
  - Fora do plano: `AVALIADOR_PORTA` troca a porta, e `.run/` traz configurações do IntelliJ, a pedido do usuário.
  - As instruções dos agentes não precisaram de ajuste.

### SI-01.17 — Documentar e conferir em clone limpo
- **Status:** completed
- **Tests:** no tests
- **Observations:**
  - Clone local do commit `89b940f`, com o `README.md` novo copiado por cima, porque ele ainda não estava commitado. Falta repetir a partir do fork no GitHub, depois do push.
  - No clone, com os comandos do README: a API subiu na porta 8000 com os dados iniciais, `uv run pytest` deu 247 passing e o fluxo do avaliador com o Gemini real aprovou os passos 1 a 14 em uma execução.
  - Um script conferiu que cada arquivo e trecho citado em Garantias existe.
  - `dados/` idêntico ao commit `be87e1d`. A chave do `.env` não aparece no histórico do Git, e o único arquivo `.env*` versionado é o `.env.example`.
  - O README registra um limite da Garantia 4: a resposta do especialista do regulamento é escrita pelo modelo, e o código não a filtra.
