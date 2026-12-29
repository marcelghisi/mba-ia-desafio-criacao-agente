import json

import pytest
from fastapi.testclient import TestClient
from modelo_falso import ModeloFalso

from aurora import config, reservas, visitantes
from aurora.api import criar_app


@pytest.fixture
def cliente():
    with TestClient(criar_app(ModeloFalso())) as cliente:
        yield cliente


def obter(cliente, caminho):
    resposta = cliente.get(caminho)
    assert resposta.status_code == 200
    return resposta.json()


def iniciais(nome, apartamento, *campos):
    """Registros de dados/ do apartamento, só com os campos da rota."""
    registros = json.loads(
        (config.DIRETORIO_DADOS / f"{nome}.json").read_text(encoding="utf-8")
    )
    return [
        {campo: registro[campo] for campo in campos}
        for registro in registros
        if registro["apartamento"] == apartamento
    ]


def test_reservas_iniciais_do_101(cliente):
    assert {"codigo": "RSV-1377", "area": "quadra", "data": "2030-03-09"} in obter(
        cliente, "/apartamentos/101/reservas"
    )


@pytest.mark.parametrize("numero", ["101", "302"])
def test_listas_iniciais_iguais_a_dados(cliente, numero):
    por_data = lambda registro: registro["data"]  # noqa: E731
    assert obter(cliente, f"/apartamentos/{numero}/reservas") == sorted(
        iniciais("reservas", numero, "codigo", "area", "data"), key=por_data
    )
    assert obter(cliente, f"/apartamentos/{numero}/visitantes") == sorted(
        iniciais("visitantes", numero, "nome", "data"), key=por_data
    )


def test_302_tem_visitante_inicial(cliente):
    lista = obter(cliente, "/apartamentos/302/visitantes")
    assert "2030-03-16" in [visitante["data"] for visitante in lista]


def test_apartamento_inexistente_devolve_lista_vazia(cliente):
    assert obter(cliente, "/apartamentos/999/reservas") == []
    assert obter(cliente, "/apartamentos/999/visitantes") == []


def test_reserva_cancelada_sai_da_lista(cliente):
    antes = obter(cliente, "/apartamentos/101/reservas")
    reservas.cancelar("101", "quadra", "2030-03-09")
    assert obter(cliente, "/apartamentos/101/reservas") == [
        reserva for reserva in antes if reserva["codigo"] != "RSV-1377"
    ]


def test_novos_registros_aparecem_em_ordem(cliente):
    for n, data in enumerate(["2031-02-02", "2031-02-01"]):
        reservas.reservar("101", "quadra", data, sessao_id="s", chamada_id=f"r{n}")
        visitantes.autorizar(
            "101", "Visitante de Teste", data, sessao_id="s", chamada_id=f"v{n}"
        )
    for rota in ("reservas", "visitantes"):
        datas = [item["data"] for item in obter(cliente, f"/apartamentos/101/{rota}")]
        assert datas == sorted(datas)
        assert {"2031-02-01", "2031-02-02"} <= set(datas)
