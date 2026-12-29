import sqlite3

import pytest
from fastapi.testclient import TestClient
from google.adk.models import LlmResponse
from google.genai import types
from modelo_falso import ModeloFalso, chamada, transferir

from aurora import banco, config
from aurora.api import criar_app


@pytest.fixture
def modelo():
    return ModeloFalso()


@pytest.fixture
def cliente(modelo):
    with TestClient(criar_app(modelo)) as cliente:
        yield cliente


def abrir(cliente, apartamento="101"):
    resposta = cliente.post("/sessoes", json={"apartamento": apartamento})
    assert resposta.status_code == 201
    return resposta.json()["session_id"]


def test_criar_sessao_devolve_so_o_id(cliente):
    resposta = cliente.post("/sessoes", json={"apartamento": "101"})
    assert resposta.status_code == 201
    assert list(resposta.json()) == ["session_id"]
    assert resposta.json()["session_id"]
    assert abrir(cliente) != resposta.json()["session_id"]


@pytest.mark.parametrize("numero", ["999", "", " 101", "101'--"])
def test_apartamento_inexistente(cliente, numero):
    resposta = cliente.post("/sessoes", json={"apartamento": numero})
    assert resposta.status_code == 422
    assert resposta.json() == {"detail": "Apartamento não encontrado."}


@pytest.mark.parametrize("corpo", [{}, {"apartamento": 101}, {"apartamento": None}, []])
def test_corpo_invalido_usa_a_lista_do_fastapi(cliente, corpo):
    resposta = cliente.post("/sessoes", json=corpo)
    assert resposta.status_code == 422
    assert isinstance(resposta.json()["detail"], list)


def test_eventos_de_sessao_nova_e_de_sessao_inexistente(cliente):
    resposta = cliente.get(f"/sessoes/{abrir(cliente)}/eventos")
    assert (resposta.status_code, resposta.json()) == (200, [])

    resposta = cliente.get("/sessoes/sessao-inexistente/eventos")
    assert resposta.status_code == 404
    assert resposta.json() == {"detail": "Sessão não encontrada."}


def test_eventos_saem_completos_e_em_ordem(cliente, modelo):
    sessao = abrir(cliente)
    final = types.Part(text="Há três áreas.", thought_signature=b"\xff\x00")
    modelo.programar(
        transferir("reservas"),
        chamada("listar_areas"),
        LlmResponse(content=types.Content(role="model", parts=[final])),
    )
    cliente.portal.call(
        cliente.app.state.atendimento.enviar, sessao, "Quais são as áreas?"
    )

    resposta = cliente.get(f"/sessoes/{sessao}/eventos")
    assert resposta.status_code == 200
    eventos = resposta.json()
    assert all(evento["id"] and evento["author"] for evento in eventos)
    partes = [parte for e in eventos for parte in e["content"]["parts"]]
    assert partes[0]["text"] == "Quais são as áreas?"
    assert [p["functionCall"]["name"] for p in partes if "functionCall" in p] == [
        "transfer_to_agent",
        "listar_areas",
    ]
    [areas] = [
        p["functionResponse"]["response"]["areas"]
        for p in partes
        if p.get("functionResponse", {}).get("name") == "listar_areas"
    ]
    assert "salao-de-festas" in {area["id"] for area in areas}
    assert partes[-1]["text"] == "Há três áreas."
    assert partes[-1]["thoughtSignature"]


def test_subida_cria_o_banco_e_mantem_o_existente(modelo):
    assert not config.caminho_banco().exists()
    with TestClient(criar_app(modelo)):
        with banco.escrita() as conexao:
            conexao.execute("DELETE FROM visitantes")
    with TestClient(criar_app(modelo)):
        with banco.leitura() as conexao:
            assert not conexao.execute("SELECT 1 FROM visitantes").fetchone()


def test_banco_de_outra_versao_impede_a_subida(modelo):
    banco.preparar()
    with sqlite3.connect(config.caminho_banco()) as conexao:
        conexao.execute(f"PRAGMA user_version = {banco.VERSAO_ESQUEMA + 1}")
    conexao.close()
    with pytest.raises(banco.VersaoIncompativel, match="aurora.restaurar"):
        with TestClient(criar_app(modelo)):
            pass


def test_rotas_seguem_o_contrato(cliente):
    rotas = cliente.get("/openapi.json").json()["paths"]
    assert {
        "/sessoes",
        "/sessoes/{session_id}/eventos",
        "/apartamentos/{numero}/reservas",
        "/apartamentos/{numero}/visitantes",
    } <= set(rotas)
