"""Garantia 5: dois apartamentos aprovam a mesma área e data ao mesmo tempo."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from modelo_falso import ModeloFalso, eco
from morador import Morador

from aurora.api import criar_app

DATAS = ["2030-05-11"] + [f"2031-08-{dia:02}" for dia in range(1, 10)]


@pytest.fixture
def modelo():
    return ModeloFalso()


@pytest.fixture
def cliente(modelo):
    with TestClient(criar_app(modelo)) as cliente:
        yield cliente


def resultado_da_reserva(morador):
    """O último retorno de reservar_area gravado nos eventos da sessão."""
    retornos = [
        parte["functionResponse"]["response"]
        for evento in morador.eventos
        for parte in evento["content"]["parts"]
        if parte.get("functionResponse", {}).get("name") == "reservar_area"
    ]
    return retornos[-1]


@pytest.mark.parametrize("data", DATAS)
def test_uma_aprovacao_vence_e_a_outra_e_recusada_sem_erro(cliente, modelo, data):
    moradores = [Morador(cliente, modelo, numero) for numero in ("101", "201")]
    ids = [morador.pedir_salao(data)["id"] for morador in moradores]
    modelo.programar(eco, eco)
    largada = Barrier(2)

    def aprovar(morador, id_):
        largada.wait(timeout=10)
        return cliente.post(
            f"{morador.rota}/confirmacoes", json={"id": id_, "confirmado": True}
        )

    with ThreadPoolExecutor(2) as executor:
        respostas = list(executor.map(aprovar, moradores, ids))

    assert [r.status_code for r in respostas] == [200, 200]
    assert [r.json()["confirmacoes_pendentes"] for r in respostas] == [[], []]
    assert sum(morador.vezes_no_salao(data) for morador in moradores) == 1

    vencedor, perdedor = sorted(moradores, key=lambda m: -m.vezes_no_salao(data))
    reserva = resultado_da_reserva(vencedor)
    recusa = resultado_da_reserva(perdedor)
    assert (reserva["status"], recusa["status"]) == ("reservada", "data_ocupada")
    assert reserva["codigo"] not in str(perdedor.eventos)
