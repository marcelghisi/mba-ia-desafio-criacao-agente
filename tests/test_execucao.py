import asyncio

import pytest
from google.adk.models import LlmResponse
from google.genai import types
from modelo_falso import ModeloFalso, chamada, texto, transferir

from aurora import banco, config, reservas
from aurora.execucao import Atendimento, ConfirmacaoNaoPendente, SessaoInexistente

SALAO = "salao-de-festas"
DATA = "2031-05-10"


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


def vezes_reservado(apartamento="101"):
    return [
        (r.area, r.data) for r in reservas.listar_do_apartamento(apartamento)
    ].count((SALAO, DATA))


async def abrir_pendencia(atendimento, modelo, apartamento="101"):
    sessao = await atendimento.criar_sessao(apartamento)
    modelo.programar(
        transferir("reservas"), chamada("reservar_area", area=SALAO, data=DATA)
    )
    resposta = await atendimento.enviar(sessao, "Reserve o salão")
    [pendencia] = resposta.pendentes
    return sessao, pendencia, resposta


def test_pedido_com_taxa_para_na_confirmacao(atendimento, modelo, laco):
    _, pendencia, resposta = laco.run(abrir_pendencia(atendimento, modelo))
    assert resposta.texto == ""
    assert pendencia.acao == "reservar_area"
    assert vezes_reservado() == 0


def test_aprovacao_repetida_e_recusada_sem_gerar_evento(atendimento, modelo, laco):
    async def cenario():
        sessao, pendencia, _ = await abrir_pendencia(atendimento, modelo)
        modelo.programar(texto("Salão reservado."))
        resposta = await atendimento.confirmar(sessao, pendencia.id, True)
        assert resposta.texto == "Salão reservado."
        assert resposta.pendentes == []

        antes = await atendimento.eventos(sessao)
        for confirmado in (True, False):
            with pytest.raises(ConfirmacaoNaoPendente):
                await atendimento.confirmar(sessao, pendencia.id, confirmado)
        assert await atendimento.eventos(sessao) == antes

    laco.run(cenario())
    assert vezes_reservado() == 1


def test_aprovacoes_simultaneas_executam_uma_vez(atendimento, modelo, laco):
    async def cenario():
        sessao, pendencia, _ = await abrir_pendencia(atendimento, modelo)
        modelo.programar(texto("Salão reservado."))
        return await asyncio.gather(
            *(atendimento.confirmar(sessao, pendencia.id, True) for _ in range(5)),
            return_exceptions=True,
        )

    resultados = laco.run(cenario())
    recusadas = [r for r in resultados if isinstance(r, ConfirmacaoNaoPendente)]
    assert len(recusadas) == 4
    assert modelo.restantes == 0
    assert vezes_reservado() == 1


def test_id_de_outra_sessao_e_recusado_e_continua_pendente(atendimento, modelo, laco):
    async def cenario():
        origem, pendencia, _ = await abrir_pendencia(atendimento, modelo)
        outra = await atendimento.criar_sessao("302")
        with pytest.raises(ConfirmacaoNaoPendente):
            await atendimento.confirmar(outra, pendencia.id, True)
        assert await atendimento.eventos(outra) == []
        assert vezes_reservado("101") == vezes_reservado("302") == 0

        modelo.programar(texto("Salão reservado."))
        await atendimento.confirmar(origem, pendencia.id, True)

    laco.run(cenario())
    assert vezes_reservado("101") == 1
    assert vezes_reservado("302") == 0


def test_mensagem_com_pendencia_aberta_nao_a_responde(atendimento, modelo, laco):
    async def cenario():
        sessao, pendencia, _ = await abrir_pendencia(atendimento, modelo)
        modelo.programar(texto("Use a confirmação."))
        resposta = await atendimento.enviar(sessao, "Já estou confirmando aqui")
        assert resposta.texto == "Use a confirmação."
        assert resposta.pendentes == [pendencia]

    laco.run(cenario())
    assert vezes_reservado() == 0


def test_thought_nao_aparece_na_resposta(atendimento, modelo, laco):
    async def cenario():
        sessao = await atendimento.criar_sessao("101")
        partes = [
            types.Part(text="raciocínio interno", thought=True),
            types.Part(text="Olá, posso ajudar?"),
        ]
        modelo.programar(
            LlmResponse(content=types.Content(role="model", parts=partes))
        )
        return await atendimento.enviar(sessao, "Oi")

    assert laco.run(cenario()).texto == "Olá, posso ajudar?"


def test_sessao_inexistente_e_recusada(atendimento, modelo, laco):
    async def cenario():
        for acao in (
            atendimento.enviar("nao-existe", "Oi"),
            atendimento.confirmar("nao-existe", "id", True),
            atendimento.eventos("nao-existe"),
        ):
            with pytest.raises(SessaoInexistente):
                await acao

    laco.run(cenario())
    assert modelo.pedidos == []


def test_trava_segura_a_propria_sessao_e_libera_as_outras(atendimento, modelo, laco):
    async def cenario():
        ocupada = await atendimento.criar_sessao("101")
        livre = await atendimento.criar_sessao("302")
        modelo.programar(texto("primeira"), texto("segunda"))
        async with atendimento._trava(ocupada):
            espera = asyncio.create_task(atendimento.enviar(ocupada, "Oi"))
            resposta = await asyncio.wait_for(atendimento.enviar(livre, "Oi"), 10)
            assert resposta.texto == "primeira"
            assert not espera.done()
        assert (await asyncio.wait_for(espera, 10)).texto == "segunda"

    laco.run(cenario())


def test_sessao_fica_gravada_em_disco(atendimento, modelo, laco):
    async def cenario():
        sessao, pendencia, _ = await abrir_pendencia(atendimento, modelo)
        novo = Atendimento(modelo)
        modelo.programar(texto("Salão reservado."))
        await novo.confirmar(sessao, pendencia.id, True)

    laco.run(cenario())
    assert config.caminho_sessoes().is_file()
    assert vezes_reservado() == 1
