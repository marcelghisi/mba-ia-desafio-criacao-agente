"""Garantia 3: uma nova instância da API continua de onde a anterior parou."""

from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from modelo_falso import ModeloFalso, chamada, eco, texto, transferir
from morador import DATA, Morador

from aurora.api import criar_app

VISITANTE = "Visitante de Teste"


@pytest.fixture
def modelo():
    return ModeloFalso()


@contextmanager
def api_no_ar(modelo, *moradores):
    """Sobe uma instância nova e liga a ela os moradores que já conversavam."""
    with TestClient(criar_app(modelo)) as cliente:
        for morador in moradores:
            morador.cliente = cliente
        yield cliente


def test_eventos_continuam_e_a_conversa_segue(modelo):
    with api_no_ar(modelo) as cliente:
        morador = Morador(cliente, modelo)
        morador.dizer(
            "Quais são as áreas?", transferir("reservas"), chamada("listar_areas"), eco
        )
        antes = morador.eventos
    assert len(antes) > 1

    with api_no_ar(modelo, morador):
        assert morador.eventos == antes
        assert morador.dizer("Obrigado", texto("De nada!"))["resposta"] == "De nada!"
        depois = morador.eventos
        assert depois[: len(antes)] == antes
        assert len(depois) > len(antes)

    # O modelo recebeu a conversa anterior, e não só a mensagem nova.
    assert "Quais são as áreas?" in str(modelo.pedidos[-1].contents)


def test_pedido_feito_antes_e_aprovado_depois(modelo):
    with api_no_ar(modelo) as cliente:
        morador = Morador(cliente, modelo)
        pendencia = morador.pedir_salao()

    with api_no_ar(modelo, morador):
        assert morador.salao_reservado == 0
        corpo = morador.responder(pendencia["id"], True, texto("Salão reservado."))
        assert corpo == {"resposta": "Salão reservado.", "confirmacoes_pendentes": []}
        assert morador.salao_reservado == 1
        morador.responder(pendencia["id"], True, status=409)
        assert morador.salao_reservado == 1

    # A confirmação já respondida também não volta a valer em outro reinício.
    with api_no_ar(modelo, morador):
        morador.responder(pendencia["id"], True, status=409)
        assert morador.salao_reservado == 1


def test_apartamento_da_sessao_continua_o_mesmo(modelo):
    with api_no_ar(modelo) as cliente:
        morador = Morador(cliente, modelo, "302")

    with api_no_ar(modelo, morador):
        corpo = morador.dizer(
            "Minhas reservas",
            transferir("reservas"),
            chamada("listar_minhas_reservas"),
            eco,
        )
    assert "RSV-4821" in corpo["resposta"]
    assert "RSV-1377" not in corpo["resposta"]


def test_reservas_cancelamentos_e_visitantes_continuam(modelo):
    with api_no_ar(modelo) as cliente:
        morador = Morador(cliente, modelo)
        morador.dizer(
            "Cancele a quadra",
            transferir("reservas"),
            chamada("cancelar_reserva", area="quadra", data="2030-03-09"),
            texto("Cancelada."),
        )
        salao = morador.pedir_salao()
        morador.responder(salao["id"], True, texto("Reservado."))
        [visita] = morador.dizer(
            "Libere a entrada",
            transferir("visitantes"),
            chamada("autorizar_visitante", nome=VISITANTE, data=DATA),
        )["confirmacoes_pendentes"]
        morador.responder(visita["id"], True, texto("Autorizado."))
        reservas, visitantes = morador.listar("reservas"), morador.listar("visitantes")

    with api_no_ar(modelo, morador):
        assert morador.listar("reservas") == reservas
        assert morador.listar("visitantes") == visitantes
        assert morador.salao_reservado == 1
        assert "RSV-1377" not in [r["codigo"] for r in reservas]
        assert {"nome": VISITANTE, "data": DATA} in visitantes
