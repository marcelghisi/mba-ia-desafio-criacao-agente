import asyncio
import json

import pytest

from aurora import banco, visitantes
from aurora.tools import visitantes as tools


@pytest.fixture(autouse=True)
def banco_pronto(diretorio_var):
    banco.preparar()


@pytest.fixture
def nada_gravado():
    def foto():
        with banco.leitura() as conexao:
            return [tuple(v) for v in conexao.execute("SELECT * FROM visitantes ORDER BY id")]

    antes = foto()
    yield
    assert foto() == antes


def test_lista_so_os_visitantes_do_apartamento_da_sessao(contexto):
    respostas = {n: tools.listar_meus_visitantes(contexto(n)) for n in ("101", "302")}
    nomes = {
        n: {v.nome for v in visitantes.listar_do_apartamento(n)} for n in ("101", "302")
    }
    # why: sem visitantes dos dois lados, o teste passaria sem provar nada.
    assert nomes["302"]
    assert {v["nome"] for v in respostas["302"]["visitantes"]} == nomes["302"]
    for nome in nomes["302"]:
        assert nome not in json.dumps(respostas["101"], ensure_ascii=False)


@pytest.mark.parametrize("confirmada", [None, False])
def test_sem_aprovacao_nada_e_gravado(contexto, nada_gravado, confirmada):
    resposta = tools.autorizar_visitante(
        "Visita Teste", "2031-01-01", contexto(confirmada=confirmada)
    )
    assert resposta["status"] == "nao_confirmada"


def test_com_aprovacao_grava_no_apartamento_da_sessao(contexto):
    resposta = tools.autorizar_visitante(
        " Visita Teste ", "2031-01-01", contexto("201", confirmada=True)
    )
    assert resposta == {"status": "autorizado", "nome": "Visita Teste", "data": "2031-01-01"}
    gravado = visitantes.Visitante("Visita Teste", "2031-01-01")
    assert gravado in visitantes.listar_do_apartamento("201")
    assert gravado not in visitantes.listar_do_apartamento("101")


def test_mesma_chamada_grava_uma_vez(contexto):
    antes = len(visitantes.listar_do_apartamento("101"))
    for _ in range(2):
        tools.autorizar_visitante("Visita Teste", "2031-01-01", contexto(confirmada=True))
    assert len(visitantes.listar_do_apartamento("101")) == antes + 1


@pytest.mark.parametrize(
    ("nome", "data"),
    [
        ("", "2031-01-01"), ("  ", "2031-01-01"), (None, "2031-01-01"),
        ("Visita Teste", "2030-02-30"), ("Visita Teste", "20300420"), ("Visita Teste", None),
    ],
)
def test_dados_invalidos_nao_gravam_nem_com_aprovacao(contexto, nada_gravado, nome, data):
    resposta = tools.autorizar_visitante(nome, data, contexto(confirmada=True))
    assert resposta["status"] == "dados_invalidos"
    assert resposta["motivo"]


def test_toda_autorizacao_exige_confirmacao(contexto):
    exigencia = {
        t.name: asyncio.run(t.check_require_confirmation({}, contexto())) for t in tools.TOOLS
    }
    assert exigencia == {"listar_meus_visitantes": False, "autorizar_visitante": True}


def test_o_modelo_so_ve_nome_e_data():
    parametros = {}
    for t in tools.TOOLS:
        declaracao = t._get_declaration().model_dump(exclude_none=True)
        esquema = declaracao.get("parameters_json_schema") or declaracao.get("parameters") or {}
        parametros[t.name] = set(esquema.get("properties", {}))
    assert parametros == {
        "listar_meus_visitantes": set(),
        "autorizar_visitante": {"nome", "data"},
    }
