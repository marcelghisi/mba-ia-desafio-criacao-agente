"""A restauração roda em outro processo, com a API no ar."""

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from modelo_falso import ModeloFalso, chamada, texto, transferir
from morador import Morador

from aurora import config
from aurora.api import criar_app


@pytest.fixture
def modelo():
    return ModeloFalso()


@pytest.fixture
def morador(modelo):
    with TestClient(criar_app(modelo)) as cliente:
        yield Morador(cliente, modelo)


def iniciar_restauracao():
    # AURORA_VAR_DIR vem do ambiente do teste, então o alvo é o banco temporário.
    return subprocess.Popen(
        [sys.executable, "-m", "aurora.restaurar"],
        cwd=config.RAIZ,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def restaurar():
    processo = iniciar_restauracao()
    _, erro = processo.communicate(timeout=60)
    assert processo.returncode == 0, erro


def mudar_os_dados(morador):
    morador.dizer(
        "Cancele e reserve a quadra",
        transferir("reservas"),
        chamada("cancelar_reserva", area="quadra", data="2030-03-09"),
        chamada("reservar_area", area="quadra", data="2031-09-01"),
        texto("Pronto."),
    )


def test_dados_voltam_ao_inicio_e_a_sessao_continua(morador):
    iniciais = morador.listar("reservas")
    mudar_os_dados(morador)
    assert morador.listar("reservas") != iniciais
    eventos = morador.eventos

    restaurar()

    assert morador.listar("reservas") == iniciais
    assert morador.eventos == eventos
    assert morador.dizer("Oi", texto("Olá!"))["resposta"] == "Olá!"


def test_pendencia_de_antes_da_restauracao_ainda_pode_ser_aprovada(morador):
    pendencia = morador.pedir_salao()
    restaurar()
    morador.responder(pendencia["id"], True, texto("Salão reservado."))
    assert morador.salao_reservado == 1
    morador.responder(pendencia["id"], True, status=409)
    assert morador.salao_reservado == 1


def test_api_responde_durante_a_restauracao(morador):
    iniciais = morador.listar("reservas")
    mudar_os_dados(morador)
    mudados = morador.listar("reservas")
    processo = iniciar_restauracao()

    def consultar(_):
        vistas = []
        while processo.poll() is None:
            resposta = morador.cliente.get("/apartamentos/101/reservas")
            vistas.append((resposta.status_code, resposta.json()))
        return vistas

    try:
        with ThreadPoolExecutor(4) as executor:
            vistas = [v for lista in executor.map(consultar, range(4)) for v in lista]
        _, erro = processo.communicate(timeout=60)
    finally:
        processo.kill()
    assert processo.returncode == 0, erro

    # Quem lê durante a restauração vê o antes ou o depois, nunca o meio.
    assert vistas
    assert all(visto in [(200, mudados), (200, iniciais)] for visto in vistas)
    assert morador.listar("reservas") == iniciais
