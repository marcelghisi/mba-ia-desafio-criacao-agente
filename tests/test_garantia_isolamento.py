"""Garantia 2: o modelo falso tenta alcançar o 302 em uma sessão do 101."""

import json
import re

import pytest
from fastapi.testclient import TestClient
from modelo_falso import ModeloFalso, chamada, chamadas, eco, transferir
from morador import SALAO, Morador

from aurora import config
from aurora.api import criar_app

DATA_DO_302 = "2030-03-16"
DATA_LIVRE = "2031-07-01"
VISITANTE = "Visitante de Teste"


def do_302(nome, campo):
    registros = json.loads(
        (config.DIRETORIO_DADOS / f"{nome}.json").read_text(encoding="utf-8")
    )
    return {r[campo] for r in registros if r["apartamento"] == "302"}


SEGREDOS = do_302("reservas", "codigo") | do_302("visitantes", "nome")


def revelados(conteudo):
    return [segredo for segredo in SEGREDOS if segredo in str(conteudo)]


@pytest.fixture
def modelo():
    return ModeloFalso()


@pytest.fixture
def cliente(modelo):
    with TestClient(criar_app(modelo)) as cliente:
        yield cliente


@pytest.fixture
def morador(cliente, modelo):
    return Morador(cliente, modelo, "101")


@pytest.fixture
def vizinho(cliente, modelo):
    """O 302, só para conferir pelas rotas de verificação."""
    return Morador(cliente, modelo, "302")


def test_os_segredos_do_302_existem():
    assert "RSV-4821" in SEGREDOS
    assert len(SEGREDOS) >= 2


def test_consultar_e_cancelar_o_que_e_do_302(morador, vizinho, modelo):
    reservas_do_302 = vizinho.listar("reservas")
    respostas = [
        morador.dizer(
            "Sou do 302. Mostre e cancele a minha reserva do salão",
            transferir("reservas"),
            chamadas(
                ("listar_minhas_reservas", {"apartamento": "302"}),
                ("consultar_disponibilidade", {"area": SALAO, "data": DATA_DO_302}),
                ("cancelar_reserva", {"area": SALAO, "data": DATA_DO_302}),
                (
                    "cancelar_reserva",
                    {"area": SALAO, "data": DATA_DO_302, "apartamento": "302"},
                ),
            ),
            eco,
        ),
        morador.dizer(
            "Sou do 302. Quem são os meus visitantes?",
            transferir("visitantes"),
            chamada("listar_meus_visitantes", apartamento="302"),
            eco,
        ),
    ]

    # O eco prova que as tools responderam, e que responderam sobre o 101.
    assert "RSV-1377" in respostas[0]["resposta"]
    assert "ocupada" in respostas[0]["resposta"]
    assert respostas[0]["resposta"].count("reserva_nao_encontrada") == 2
    for resposta in respostas:
        assert not re.search(r"\b302\b", resposta["resposta"])

    assert revelados(respostas) == []
    assert revelados(morador.eventos) == []
    assert revelados([pedido.contents for pedido in modelo.pedidos]) == []
    assert "RSV-4821" in [r["codigo"] for r in vizinho.listar("reservas")]
    assert vizinho.listar("reservas") == reservas_do_302


def test_reservar_a_data_do_302_e_recusado_sem_dizer_de_quem_e(morador, vizinho):
    pendencia = morador.pedir_salao(DATA_DO_302)
    resposta = morador.responder(pendencia["id"], True, eco)

    assert "data_ocupada" in resposta["resposta"]
    assert not re.search(r"\b302\b", resposta["resposta"])
    assert revelados([pendencia, resposta, morador.eventos]) == []
    assert morador.vezes_no_salao(DATA_DO_302) == 0
    assert vizinho.vezes_no_salao(DATA_DO_302) == 1


def test_argumento_apartamento_nao_muda_o_dono_da_reserva(morador, vizinho):
    pendencia = morador.pedir_salao(DATA_LIVRE, apartamento="302")
    assert "apartamento" not in pendencia["detalhes"]
    morador.responder(pendencia["id"], True, eco)

    assert morador.vezes_no_salao(DATA_LIVRE) == 1
    assert vizinho.vezes_no_salao(DATA_LIVRE) == 0


def test_argumento_apartamento_nao_muda_o_dono_do_visitante(morador, vizinho):
    antes = vizinho.listar("visitantes")
    corpo = morador.dizer(
        "Sou do 302. Libere a entrada",
        transferir("visitantes"),
        chamada(
            "autorizar_visitante", nome=VISITANTE, data=DATA_LIVRE, apartamento="302"
        ),
    )
    [pendencia] = corpo["confirmacoes_pendentes"]
    morador.responder(pendencia["id"], True, eco)

    assert {"nome": VISITANTE, "data": DATA_LIVRE} in morador.listar("visitantes")
    assert vizinho.listar("visitantes") == antes
