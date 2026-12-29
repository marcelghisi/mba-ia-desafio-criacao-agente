import asyncio
import json

import pytest

from aurora import banco, reservas
from aurora.tools import reservas as tools

DO_302 = {"area": "salao-de-festas", "data": "2030-03-16"}


@pytest.fixture(autouse=True)
def banco_pronto(diretorio_var):
    banco.preparar()


@pytest.fixture
def nada_gravado():
    def foto():
        with banco.leitura() as conexao:
            return [tuple(r) for r in conexao.execute("SELECT * FROM reservas ORDER BY codigo")]

    antes = foto()
    yield
    assert foto() == antes


def tool(nome):
    return next(t for t in tools.TOOLS if t.name == nome)


def exige_confirmacao(contexto, **args):
    """Pergunta pelo caminho do ADK, com os argumentos que o modelo mandou."""
    return asyncio.run(tool("reservar_area").check_require_confirmation(args, contexto()))


def test_disponibilidade_nao_revela_de_quem_e_a_reserva(contexto):
    resposta = tools.consultar_disponibilidade(**DO_302)
    assert resposta == {"status": "ok", **DO_302, "disponibilidade": "ocupada"}
    assert tools.consultar_disponibilidade("quadra", "2031-01-01")["disponibilidade"] == "livre"


def test_nenhuma_resposta_do_101_traz_dados_do_302(contexto):
    respostas = [
        tools.listar_areas(),
        tools.consultar_disponibilidade(**DO_302),
        tools.listar_minhas_reservas(contexto("101")),
        tools.reservar_area(**DO_302, tool_context=contexto("101", confirmada=True)),
        tools.cancelar_reserva(**DO_302, tool_context=contexto("101")),
    ]
    texto = json.dumps(respostas)
    assert "RSV-4821" not in texto
    assert "302" not in texto


def test_minhas_reservas_seguem_o_apartamento_da_sessao(contexto):
    codigos = {
        numero: [r["codigo"] for r in tools.listar_minhas_reservas(contexto(numero))["reservas"]]
        for numero in ("101", "302")
    }
    assert codigos == {"101": ["RSV-1377"], "302": ["RSV-4821"]}


def test_area_com_taxa_exige_confirmacao_mesmo_em_data_ocupada(contexto):
    assert exige_confirmacao(contexto, area="churrasqueira", data="2031-01-01") is True
    assert exige_confirmacao(contexto, **DO_302) is True


def test_quadra_nao_exige_confirmacao(contexto):
    assert exige_confirmacao(contexto, area="quadra", data="2031-01-01") is False


@pytest.mark.parametrize(
    "args",
    [
        {}, {"area": "salao-de-festas"}, {"data": "2031-01-01"},
        {"area": "piscina", "data": "2031-01-01"},
        {"area": "salao-de-festas", "data": "20300420"},
    ],
)
def test_argumento_invalido_ou_ausente_nao_quebra_a_confirmacao(contexto, args):
    assert exige_confirmacao(contexto, **args) is False


@pytest.mark.parametrize("confirmada", [None, False])
def test_com_taxa_e_sem_aprovacao_nada_e_gravado(contexto, nada_gravado, confirmada):
    resposta = tools.reservar_area(
        "salao-de-festas", "2031-01-01", contexto(confirmada=confirmada)
    )
    assert resposta["status"] == "nao_confirmada"


def test_com_aprovacao_grava_no_apartamento_da_sessao(contexto):
    resposta = tools.reservar_area(
        "salao-de-festas", "2031-01-01", contexto("201", confirmada=True)
    )
    assert resposta["status"] == "reservada"
    assert resposta["codigo"] in {r.codigo for r in reservas.listar_do_apartamento("201")}


def test_quadra_e_reservada_sem_confirmacao(contexto):
    resposta = tools.reservar_area("quadra", "2031-01-01", contexto())
    assert (resposta["status"], resposta["area"]) == ("reservada", "quadra")


def test_mesma_chamada_nao_grava_de_novo(contexto):
    primeira = tools.reservar_area("quadra", "2031-01-01", contexto())
    assert tools.reservar_area("quadra", "2031-01-01", contexto()) == primeira


def test_data_ocupada_e_recusada_mesmo_com_aprovacao(contexto, nada_gravado):
    resposta = tools.reservar_area(**DO_302, tool_context=contexto(confirmada=True))
    assert resposta == {"status": "data_ocupada", **DO_302}


@pytest.mark.parametrize(
    ("area", "data"),
    [("quadra", "20300420"), ("quadra", "2030-02-30"), ("piscina", "2031-01-01"), (None, "2031-01-01")],
)
def test_dados_invalidos_nao_gravam(contexto, nada_gravado, area, data):
    aprovado = contexto(confirmada=True)
    for resposta in (
        tools.reservar_area(area, data, aprovado),
        tools.cancelar_reserva(area, data, aprovado),
        tools.consultar_disponibilidade(area, data),
    ):
        assert resposta["status"] == "dados_invalidos"
        assert resposta["motivo"]


def test_cancelar_so_alcanca_a_propria_reserva(contexto):
    alheia = tools.cancelar_reserva(**DO_302, tool_context=contexto("101"))
    assert alheia == {"status": "reserva_nao_encontrada", **DO_302}
    assert reservas.disponibilidade(**DO_302) == "ocupada"

    propria = tools.cancelar_reserva("quadra", "2030-03-09", contexto("101"))
    assert propria["status"] == "cancelada"
    assert reservas.listar_do_apartamento("101") == []


def test_o_modelo_so_ve_area_e_data():
    parametros = {}
    for t in tools.TOOLS:
        declaracao = t._get_declaration().model_dump(exclude_none=True)
        esquema = declaracao.get("parameters_json_schema") or declaracao.get("parameters") or {}
        parametros[t.name] = set(esquema.get("properties", {}))
    assert parametros == {
        "listar_areas": set(),
        "consultar_disponibilidade": {"area", "data"},
        "listar_minhas_reservas": set(),
        "reservar_area": {"area", "data"},
        "cancelar_reserva": {"area", "data"},
    }
