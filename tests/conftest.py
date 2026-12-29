from types import SimpleNamespace

import pytest
from google.adk.tools.tool_confirmation import ToolConfirmation


@pytest.fixture(autouse=True)
def diretorio_var(tmp_path, monkeypatch):
    """Isola os bancos e garante que nenhum teste alcance o Gemini."""
    caminho = tmp_path / "var"
    monkeypatch.setenv("AURORA_VAR_DIR", str(caminho))
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    return caminho


@pytest.fixture
def contexto():
    """Cria o contexto que o ADK entregaria à tool."""

    def criar(apartamento="101", confirmada=None, sessao="s1", chamada="c1"):
        return SimpleNamespace(
            state={"apartamento": apartamento},
            session=SimpleNamespace(id=sessao),
            function_call_id=chamada,
            tool_confirmation=(
                None if confirmada is None else ToolConfirmation(confirmed=confirmada)
            ),
        )

    return criar
