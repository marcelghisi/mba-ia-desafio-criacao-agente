import pytest


@pytest.fixture(autouse=True)
def diretorio_var(tmp_path, monkeypatch):
    """Isola os bancos e garante que nenhum teste alcance o Gemini."""
    caminho = tmp_path / "var"
    monkeypatch.setenv("AURORA_VAR_DIR", str(caminho))
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    return caminho
