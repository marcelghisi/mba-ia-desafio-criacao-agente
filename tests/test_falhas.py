import asyncio
import logging

import httpx
import httpx2
import pytest
from google.genai import errors
from modelo_falso import ModeloFalso, chamada, chamadas, erro, texto, transferir

from aurora import banco, reservas, visitantes
from aurora.execucao import Atendimento
from aurora.falhas import NEGADO, FalhaDoModelo

SALAO = "salao-de-festas"
DATA = "2031-05-10"
VISITANTE = "Visitante de Teste"

FALHAS = {
    "cota esgotada": lambda: errors.ClientError(
        429, {"error": {"status": "RESOURCE_EXHAUSTED", "message": "cota"}}
    ),
    "erro do servidor": lambda: errors.ServerError(
        503, {"error": {"status": "UNAVAILABLE", "message": "fora do ar"}}
    ),
    "sem conexão": lambda: httpx2.ConnectError("sem rede"),
    "timeout": lambda: httpx2.ReadTimeout("demorou"),
    "sem conexão, httpx": lambda: httpx.ConnectError("sem rede"),
    "timeout, httpx": lambda: httpx.ReadTimeout("demorou"),
    "error_code": lambda: erro("SAFETY"),
    "resposta vazia": lambda: texto(""),
    "agente inexistente": lambda: transferir("financeiro"),
}


@pytest.fixture(params=FALHAS.values(), ids=FALHAS.keys())
def falha(request):
    return request.param()


@pytest.fixture
def modelo():
    return ModeloFalso()


@pytest.fixture
def laco():
    with asyncio.Runner() as laco:
        yield laco


@pytest.fixture
def atendimento(modelo, diretorio_var):
    banco.preparar()
    return Atendimento(modelo)


def do_salao(apartamento="101"):
    return [
        r
        for r in reservas.listar_do_apartamento(apartamento)
        if (r.area, r.data) == (SALAO, DATA)
    ]


async def pedir(atendimento, modelo, especialista, tool, **args):
    """Abre uma pendência e devolve a sessão e o id dela."""
    sessao = await atendimento.criar_sessao("101")
    modelo.programar(transferir(especialista), chamada(tool, **args))
    resposta = await atendimento.enviar(sessao, "Um pedido")
    return sessao, resposta.pendentes[0].id


def pedir_salao(atendimento, modelo):
    return pedir(atendimento, modelo, "reservas", "reservar_area", area=SALAO, data=DATA)


def test_falha_sem_resultado_de_tool_e_a_sessao_continua(
    atendimento, modelo, laco, falha
):
    async def cenario():
        sessao = await atendimento.criar_sessao("101")
        modelo.programar(falha)
        with pytest.raises(FalhaDoModelo):
            await atendimento.enviar(sessao, "Oi")
        modelo.programar(texto("Olá!"))
        return await atendimento.enviar(sessao, "Oi de novo")

    assert laco.run(cenario()).texto == "Olá!"


# why: o especialista não tem a tool de transferência, então esse caso só
# existe no principal.
SO_DO_ESPECIALISTA = [nome for nome in FALHAS if nome != "agente inexistente"]


@pytest.mark.parametrize("nome", SO_DO_ESPECIALISTA)
def test_falha_depois_de_aprovacao_gravada_informa_a_reserva(
    atendimento, modelo, laco, nome
):
    async def cenario():
        sessao, id_ = await pedir_salao(atendimento, modelo)
        modelo.programar(FALHAS[nome]())
        return await atendimento.confirmar(sessao, id_, True)

    resposta = laco.run(cenario())
    [reserva] = do_salao()
    assert resposta.texto == (
        f"Reserva confirmada: {SALAO} em {DATA}, código {reserva.codigo}."
    )
    assert resposta.pendentes == []


@pytest.mark.parametrize("nome", SO_DO_ESPECIALISTA)
def test_falha_depois_da_negativa_diz_que_nao_foi_confirmado(
    atendimento, modelo, laco, nome
):
    async def cenario():
        sessao, id_ = await pedir_salao(atendimento, modelo)
        modelo.programar(FALHAS[nome]())
        return await atendimento.confirmar(sessao, id_, False)

    resposta = laco.run(cenario())
    assert resposta.texto == NEGADO
    assert resposta.pendentes == []
    assert do_salao() == []


def test_falha_depois_de_data_ocupada_nao_revela_de_quem_e(atendimento, modelo, laco):
    async def cenario():
        sessao, id_ = await pedir_salao(atendimento, modelo)
        reservas.reservar("302", SALAO, DATA, sessao_id="s", chamada_id="c")
        modelo.programar(FALHAS["timeout"]())
        return await atendimento.confirmar(sessao, id_, True)

    resposta = laco.run(cenario())
    assert resposta.texto == (
        f"A data {DATA} já está ocupada para {SALAO}. Nada foi reservado."
    )
    [de_terceiro] = do_salao("302")
    assert de_terceiro.codigo not in resposta.texto
    assert "302" not in resposta.texto


def test_falha_depois_de_autorizar_visitante(atendimento, modelo, laco):
    async def cenario():
        sessao, id_ = await pedir(
            atendimento,
            modelo,
            "visitantes",
            "autorizar_visitante",
            nome=VISITANTE,
            data=DATA,
        )
        modelo.programar(FALHAS["cota esgotada"]())
        return await atendimento.confirmar(sessao, id_, True)

    assert laco.run(cenario()).texto == f"Visitante autorizado: {VISITANTE} em {DATA}."
    assert VISITANTE in [v.nome for v in visitantes.listar_do_apartamento("101")]


def test_varios_resultados_saem_na_ordem(atendimento, modelo, laco):
    async def cenario():
        sessao = await atendimento.criar_sessao("101")
        quadra = {"area": "quadra", "data": DATA}
        modelo.programar(
            transferir("reservas"),
            chamada("reservar_area", **quadra),
            chamadas(
                ("cancelar_reserva", quadra),
                ("cancelar_reserva", {"area": SALAO, "data": DATA}),
                ("cancelar_reserva", {"area": "piscina", "data": DATA}),
            ),
            FALHAS["erro do servidor"](),
        )
        return await atendimento.enviar(sessao, "Reserve e cancele")

    linhas = laco.run(cenario()).texto.split("\n")
    assert linhas[0].startswith(f"Reserva confirmada: quadra em {DATA}, código RSV-")
    assert linhas[1:3] == [
        f"Reserva cancelada: quadra em {DATA}.",
        f"Você não tem reserva ativa de {SALAO} em {DATA}. Nada foi cancelado.",
    ]
    assert linhas[3].startswith("Não foi possível concluir o pedido: ")
    assert len(linhas) == 4


def test_falha_depois_de_consulta_nao_vira_resultado(atendimento, modelo, laco):
    async def cenario():
        sessao = await atendimento.criar_sessao("101")
        modelo.programar(
            transferir("reservas"), chamada("listar_areas"), FALHAS["timeout"]()
        )
        with pytest.raises(FalhaDoModelo):
            await atendimento.enviar(sessao, "Quais áreas existem?")

    laco.run(cenario())


def test_pedido_que_so_abriu_a_confirmacao_nao_relata_resultado(
    atendimento, modelo, laco
):
    async def cenario():
        sessao = await atendimento.criar_sessao("101")
        modelo.programar(
            transferir("reservas"), chamada("reservar_area", area=SALAO, data=DATA)
        )
        aberta = await atendimento.enviar(sessao, "Reserve o salão")
        assert aberta.texto == ""
        assert len(aberta.pendentes) == 1

        # Uma falha posterior também não pode relatar o pedido em aberto.
        modelo.programar(FALHAS["timeout"]())
        with pytest.raises(FalhaDoModelo):
            await atendimento.enviar(sessao, "E aí?")

        modelo.programar(texto("Aguardando a confirmação."))
        assert (await atendimento.enviar(sessao, "Oi")).pendentes == aberta.pendentes

    laco.run(cenario())


@pytest.mark.parametrize("excecao", [RuntimeError, ValueError, KeyError])
def test_erro_do_nosso_codigo_nao_vira_falha_do_modelo(
    atendimento, modelo, laco, monkeypatch, caplog, excecao
):
    def quebrar(*args, **kwargs):
        raise excecao("defeito nosso")

    monkeypatch.setattr(reservas, "reservar", quebrar)

    async def cenario():
        sessao = await atendimento.criar_sessao("101")
        modelo.programar(
            transferir("reservas"), chamada("reservar_area", area="quadra", data=DATA)
        )
        with pytest.raises(excecao, match="defeito nosso"):
            await atendimento.enviar(sessao, "Reserve a quadra")

    laco.run(cenario())
    # O rastro do nosso defeito continua no log, para ser corrigido.
    assert "defeito nosso" in caplog.text


def test_log_traz_tipo_e_sessao_sem_a_conversa(atendimento, modelo, laco, caplog):
    caplog.set_level(logging.WARNING)

    async def cenario():
        sessao = await atendimento.criar_sessao("101")
        modelo.programar(
            errors.ClientError(429, {"error": {"message": "eco: frase-do-morador"}})
        )
        with pytest.raises(FalhaDoModelo):
            await atendimento.enviar(sessao, "frase-do-morador")
        return sessao

    sessao = laco.run(cenario())
    [linha] = [r.getMessage() for r in caplog.records if r.name == "aurora.falhas"]
    assert sessao in linha
    assert "ClientError 429" in linha
    assert "frase-do-morador" not in caplog.text
