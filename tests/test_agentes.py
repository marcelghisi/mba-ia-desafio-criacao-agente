import asyncio

import pytest
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from modelo_falso import ModeloFalso, chamada, texto, transferir

from aurora import banco, config, reservas
from aurora.agentes import NOME_APP, montar_app

TOOLS_RESERVAS = {
    "listar_areas",
    "consultar_disponibilidade",
    "listar_minhas_reservas",
    "reservar_area",
    "cancelar_reserva",
}
TOOLS_VISITANTES = {"listar_meus_visitantes", "autorizar_visitante"}


@pytest.fixture(autouse=True)
def banco_pronto(diretorio_var):
    banco.preparar()


def conversar(modelo, *mensagens):
    """Envia as mensagens numa sessão do 101; devolve os eventos de cada uma."""

    async def rodar():
        servico = InMemorySessionService()
        sessao = await servico.create_session(
            app_name=NOME_APP, user_id="morador", state={"apartamento": "101"}
        )
        runner = Runner(app=montar_app(modelo), session_service=servico)
        rodadas = []
        for mensagem in mensagens:
            conteudo = types.Content(role="user", parts=[types.Part(text=mensagem)])
            rodadas.append(
                [
                    evento
                    async for evento in runner.run_async(
                        user_id="morador", session_id=sessao.id, new_message=conteudo
                    )
                ]
            )
        return rodadas

    rodadas = asyncio.run(rodar())
    assert modelo.restantes == 0
    return rodadas


def respostas_de_tools(eventos):
    return [
        (evento.author, resposta.name, resposta.response)
        for evento in eventos
        for resposta in evento.get_function_responses()
    ]


def tools_vistas(modelo):
    return [set(pedido.tools_dict) for pedido in modelo.pedidos]


def test_cada_pedido_vai_ao_seu_especialista_na_mesma_sessao():
    modelo = ModeloFalso(
        transferir("reservas"),
        chamada("reservar_area", area="quadra", data="2031-01-01"),
        texto("Reservada."),
        transferir("visitantes"),
        chamada("listar_meus_visitantes"),
        texto("Aqui está a lista."),
    )
    reserva, visita = conversar(modelo, "Reserve a quadra", "Quem está autorizado?")

    autor, nome, resultado = respostas_de_tools(reserva)[-1]
    assert (autor, nome, resultado["status"]) == ("reservas", "reservar_area", "reservada")
    assert resultado["codigo"] in {r.codigo for r in reservas.listar_do_apartamento("101")}

    autor, nome, resultado = respostas_de_tools(visita)[-1]
    assert (autor, nome, resultado["status"]) == ("visitantes", "listar_meus_visitantes", "ok")
    # A segunda mensagem voltou a entrar pelo principal.
    assert visita[0].author == "principal"


def test_cada_agente_so_enxerga_as_proprias_tools():
    modelo = ModeloFalso(
        transferir("reservas"), texto("Pois não."), transferir("visitantes"), texto("Pois não.")
    )
    conversar(modelo, "reservas", "visitantes")
    assert tools_vistas(modelo) == [
        {"transfer_to_agent", "regulamento"},
        TOOLS_RESERVAS,
        {"transfer_to_agent", "regulamento"},
        TOOLS_VISITANTES,
    ]


@pytest.mark.parametrize("destino", ["principal", "visitantes"])
def test_especialista_nao_consegue_transferir(destino):
    modelo = ModeloFalso(transferir("reservas"), transferir(destino), texto("Fim."))
    (eventos,) = conversar(modelo, "Reserve a quadra")

    autor, nome, resultado = respostas_de_tools(eventos)[-1]
    assert (autor, nome) == ("reservas", "transfer_to_agent")
    assert "error" in resultado
    assert [e.actions.transfer_to_agent for e in eventos if e.actions.transfer_to_agent] == [
        "reservas"
    ]
    assert eventos[-1].author == "reservas"


@pytest.mark.parametrize("nome", sorted(TOOLS_RESERVAS | TOOLS_VISITANTES))
def test_principal_nao_executa_tool_de_especialista(nome):
    antes = reservas.listar_do_apartamento("101")
    modelo = ModeloFalso(chamada(nome, area="quadra", data="2030-03-09"), texto("Fim."))
    (eventos,) = conversar(modelo, "Oi")
    assert "error" in respostas_de_tools(eventos)[-1][2]
    assert reservas.listar_do_apartamento("101") == antes


def test_app_usa_os_modelos_configurados_e_nao_retoma_execucao():
    app = montar_app()
    assert app.name == "aurora"
    assert app.resumability_config is None
    [regulamento] = [tool.agent for tool in app.root_agent.tools]
    agentes = [app.root_agent, *app.root_agent.sub_agents, regulamento]
    modelos = {agente.name: agente.model for agente in agentes}
    assert modelos == {
        "principal": config.MODELO_PRINCIPAL,
        "reservas": config.MODELO_RESERVAS,
        "visitantes": config.MODELO_VISITANTES,
        "regulamento": config.MODELO_REGULAMENTO,
    }
