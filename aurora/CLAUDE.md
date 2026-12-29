# aurora

Pacote Python com a API, os agentes, as tools e o acesso aos dados.

Rode todos os comandos da raiz do repositório, onde fica o `pyproject.toml`:

| Para | Comando |
|---|---|
| Instalar | `uv sync` |
| Testar tudo | `uv run pytest` |
| Testar um arquivo | `uv run pytest tests/<arquivo>.py` |
| Restaurar os dados | `uv run python -m aurora.restaurar` |
| Subir a API | `uv run --env-file .env uvicorn aurora.api:app --port 8000` |

- `pytest` usa modelo falso: não chama o Gemini nem precisa de chave.
- A API roda em um único processo, porque a trava por sessão fica na memória. Não use `--workers`.
- `AURORA_VAR_DIR` troca o diretório dos bancos (padrão: `var/`). Os testes usam um diretório temporário.
- `dados/` é somente leitura.
- Não leia nem exiba o `.env`: ele guarda a chave do Gemini.
