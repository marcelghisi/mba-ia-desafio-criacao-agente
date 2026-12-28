---
libs:
  "google-adk":
    version: "2.17.1"
    context7_id: "/google/adk-python"
    fetched_at: "2026-12-28T16:55:45+0100"
  "fastapi":
    version: "0.169.1"
    context7_id: "/websites/fastapi_tiangolo"
    fetched_at: "2026-12-28T16:55:45+0100"
  "pytest":
    version: "9.2.0"
    context7_id: "/pytest-dev/pytest"
    fetched_at: "2026-12-28T16:55:45+0100"
sources_mtime:
  docs/decisions/technical-decisions-regra-e-regra.md: "2026-12-28T16:55:10+0100"
---

# Library References

Versões: `google-adk` 2.17.1 é a decisão da TD-06. `fastapi` 0.169.1 e `pytest` 9.2.0 são as mais recentes no PyPI em 2026-12-28; a 0.169.1 foi usada nos testes descartáveis. O ADK 2.17.1 aceita `fastapi>=0.133,<1` e já traz `uvicorn` e `aiosqlite`.

O Context7 serviu a documentação atual do ADK e do FastAPI, sem confirmar que corresponde a essas versões. O que está marcado como _(verificado)_ foi conferido no pacote 2.17.1 instalado ou em teste.

### google-adk

**Confirmação (TD-02)**

- `FunctionTool(func, *, require_confirmation: bool | Callable[..., bool] = False)` _(verificado)_.
- A função de `require_confirmation` recebe os mesmos argumentos da tool, inclusive o contexto, e pode ser chamada mais de uma vez: não pode ter efeito colateral. No teste, rodou uma vez no pedido e três na aprovação _(verificado)_.
- O pedido aparece como chamada de função `adk_request_confirmation`, com `args.originalFunctionCall` (a chamada retida) e `args.toolConfirmation`.
- A resposta usa o mesmo `id` e o mesmo nome, na mesma sessão:

```python
decision = types.Content(
    role="user",
    parts=[types.Part(function_response=types.FunctionResponse(
        id=pending.id,
        name="adk_request_confirmation",
        response={"confirmed": True},
    ))],
)
async for event in runner.run_async(
    user_id=user_id, session_id=session_id, new_message=decision
):
    ...
```

- Com `{"confirmed": False}`, a função não roda e o modelo recebe `{"error": "This tool call is rejected."}`.
- `tool_context.function_call_id` é o id da chamada original e se mantém após a aprovação; o id da confirmação é outro (TD-04) _(verificado)_.

**Agentes (TD-01, TD-05)**

- `LlmAgent(sub_agents=[...])`, com `disallow_transfer_to_parent=True` e `disallow_transfer_to_peers=True` nos especialistas isolados. A mensagem seguinte volta ao agente pai.
- `AgentTool(agent=...)` vai em `tools`, não em `sub_agents`. A documentação recomenda `mode="single_turn"` no lugar dele; a TD-05 escolhe `AgentTool` de propósito, para o capítulo lido não entrar nos eventos da sessão.

**Execução e sessões (TD-02, TD-03)**

- `Runner(app=App(name=..., root_agent=...), session_service=...)` é a forma recomendada. Sem `resumability_config` (TD-02).
- `from google.adk.sessions.sqlite_session_service import SqliteSessionService`; `SqliteSessionService(db_path)` _(verificado)_.

**Falhas do modelo (TD-10)** _(verificado, com modelo falso)_

- `429` e `503` chegam como exceção: `google.genai.errors.ClientError` e `ServerError`, ambas filhas de `APIError`, com `code`.
- Outros erros chegam como evento com `error_code`, sem exceção.

### fastapi

**Erros (TD-10)**

- `HTTPException(status_code=404, detail="...")` gera `{"detail": "..."}` _(verificado)_.
- Corpo inválido gera `422` com uma lista em `detail`, antes de a rota rodar _(verificado)_.
- Exceção não tratada gera `500` em texto puro _(verificado)_. Para trocar os tratadores, `@app.exception_handler(...)`; para `HTTPException`, registre a de `starlette.exceptions`.

**Ciclo de vida**

- Recursos abertos na subida e fechados na parada vão em `lifespan`; `@app.on_event` está obsoleto:

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    # antes do yield: subida
    yield
    # depois do yield: parada

app = FastAPI(lifespan=lifespan)
```

- Nos testes, use `with TestClient(app) as client`: entrar no bloco roda a subida, sair roda a parada.

### pytest

**Testes (TD-08)**

- `tmp_path` dá um diretório único por teste, útil para os arquivos SQLite.
- Fixture com limpeza usa `yield`: o que vem depois dele roda ao fim do teste, na ordem inversa da criação. Se a fixture falhar antes do `yield`, a limpeza dela não roda.
- A consulta não trouxe suporte nativo a teste `async`. Definir na implementação: `asyncio.run` dentro do teste ou um plugin.
