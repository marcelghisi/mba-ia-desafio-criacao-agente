"""Caminhos dos dados e modelo de cada agente."""

import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DIRETORIO_DADOS = RAIZ / "dados"

MODELO_PRINCIPAL = "gemini-3.8-flash"
MODELO_RESERVAS = "gemini-3.8-flash"
MODELO_VISITANTES = "gemini-3.8-flash"
MODELO_REGULAMENTO = "gemini-3.5-flash-lite"


def diretorio_var() -> Path:
    # why: lido a cada chamada para que testes e scripts troquem o diretório
    # sem tocar no banco local.
    return Path(os.environ.get("AURORA_VAR_DIR") or RAIZ / "var")


def caminho_banco() -> Path:
    return diretorio_var() / "aurora.db"


def caminho_sessoes() -> Path:
    return diretorio_var() / "sessoes.db"
