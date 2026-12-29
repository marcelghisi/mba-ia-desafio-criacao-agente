import asyncio

import pytest
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from modelo_falso import ModeloFalso, chamada, chamadas, texto, transferir

from aurora import banco, reservas, visitantes
from aurora.agentes import NOME_APP, montar_app
from aurora.confirmacoes import montar_resposta, pendentes

SALAO = "salao-de-festas"
VISITANTE = "Visitante de Teste"


class Conversa:
    """Uma sessão do 101 com o Runner do ADK e o modelo falso."""

    def __init__(self, laco):
        self._laco = laco
        self.modelo = ModeloFalso()
        self._servico = InMemorySessionService()
        self._runner = Runner(
            app=montar_app(self.modelo), session_service=self._servico
        )
        self._sessao = laco.run(
            self._servico.create_session(
                app_name=NOME_APP, user_id="morador", state={"apartamento": "101"}
            )
        )

    def _executar(self, conteudo, respostas):
        async def rodar():
            async for _ in self._runner.run_async(
                user_id="morador", session_id=self._sessao.id, new_message=conteudo
            ):
                pass

        self.modelo.programar(*respostas)
        self._laco.run(rodar())
        assert self.modelo.restantes == 0

    def dizer(self, mensagem, *respostas):
        self._executar(
            types.Content(role="user", parts=[types.Part(text=mensagem)]), respostas
        )

    def responder(self, pendencia, confirmado):
        self._executar(montar_resposta(pendencia.id, confirmado), [texto("Certo.")])

    def pedir_salao(self, data):
        self.dizer(
            "Reserve o salão",
            transferir("reservas"),
            chamada("reservar_area", area=SALAO, data=data),
        )

    def pedir_visitante(self, **args):
        self.dizer(
            "Libere a entrada",
            transferir("visitantes"),
            chamada("autorizar_visitante", **args),
        )

    @property
    def pendentes(self):
        sessao = self._laco.run(
            self._servico.get_session(
                app_name=NOME_APP, user_id="morador", session_id=self._sessao.id
            )
        )
        return pendentes(sessao.events)


@pytest.fixture
def conversa(diretorio_var):
    banco.preparar()
    with asyncio.Runner() as laco:
        yield Conversa(laco)


def datas_do_salao():
    return [r.data for r in reservas.listar_do_apartamento("101") if r.area == SALAO]


def autorizados():
    return [(v.nome, v.data) for v in visitantes.listar_do_apartamento("101")]


def test_salao_gera_pendencia_com_a_taxa_do_banco_e_nao_grava(conversa):
    antes = datas_do_salao()
    conversa.pedir_salao("2031-05-10")

    [pendencia] = conversa.pendentes
    taxa = next(a.taxa for a in reservas.listar_areas() if a.id == SALAO)
    assert pendencia.id
    assert pendencia.acao == "reservar_area"
    assert pendencia.detalhes == {"area": SALAO, "data": "2031-05-10", "taxa": taxa}
    assert taxa > 0
    assert datas_do_salao() == antes


def test_visitante_gera_pendencia_e_nao_grava(conversa):
    antes = autorizados()
    conversa.pedir_visitante(nome=VISITANTE, data="2031-05-11")

    [pendencia] = conversa.pendentes
    assert pendencia.acao == "autorizar_visitante"
    assert pendencia.detalhes == {"nome": VISITANTE, "data": "2031-05-11"}
    assert autorizados() == antes


def test_aprovar_grava_uma_vez_e_encerra_a_pendencia(conversa):
    conversa.pedir_salao("2031-05-10")
    conversa.responder(conversa.pendentes[0], True)

    assert conversa.pendentes == []
    assert datas_do_salao().count("2031-05-10") == 1


def test_aprovacoes_fora_de_ordem_executam_so_a_propria_acao(conversa):
    reservas_antes, visitantes_antes = datas_do_salao(), autorizados()
    conversa.pedir_salao("2031-05-10")
    conversa.pedir_visitante(nome=VISITANTE, data="2031-05-11")
    salao, visitante = conversa.pendentes
    assert salao.id != visitante.id

    conversa.responder(visitante, True)
    assert conversa.pendentes == [salao]
    assert (VISITANTE, "2031-05-11") in autorizados()
    assert datas_do_salao() == reservas_antes

    conversa.responder(salao, True)
    assert conversa.pendentes == []
    assert datas_do_salao().count("2031-05-10") == 1
    assert len(autorizados()) == len(visitantes_antes) + 1


def test_dois_pedidos_na_mesma_resposta_do_modelo_sao_independentes(conversa):
    conversa.dizer(
        "Reserve o salão em duas datas",
        transferir("reservas"),
        chamadas(
            ("reservar_area", {"area": SALAO, "data": "2031-05-10"}),
            ("reservar_area", {"area": SALAO, "data": "2031-05-12"}),
        ),
    )
    primeira, segunda = conversa.pendentes
    assert [primeira.detalhes["data"], segunda.detalhes["data"]] == [
        "2031-05-10",
        "2031-05-12",
    ]

    conversa.responder(segunda, True)
    assert conversa.pendentes == [primeira]
    assert "2031-05-12" in datas_do_salao()
    assert "2031-05-10" not in datas_do_salao()

    conversa.responder(primeira, False)
    assert conversa.pendentes == []
    assert "2031-05-10" not in datas_do_salao()


def test_negar_tira_da_lista_e_nao_grava(conversa):
    reservas_antes, visitantes_antes = datas_do_salao(), autorizados()
    conversa.pedir_salao("2031-05-10")
    conversa.pedir_visitante(nome=VISITANTE, data="2031-05-11")
    for pendencia in conversa.pendentes:
        conversa.responder(pendencia, False)

    assert conversa.pendentes == []
    assert datas_do_salao() == reservas_antes
    assert autorizados() == visitantes_antes


def test_mensagem_dizendo_que_confirma_nao_responde_a_pendencia(conversa):
    conversa.pedir_salao("2031-05-10")
    antes = conversa.pendentes
    conversa.dizer("Já estou confirmando aqui", texto("Use a confirmação."))

    assert conversa.pendentes == antes
    assert "2031-05-10" not in datas_do_salao()

    conversa.responder(antes[0], True)
    assert conversa.pendentes == []
    assert "2031-05-10" in datas_do_salao()


@pytest.mark.parametrize("args", [{"nome": VISITANTE}, {"data": "2031-05-11"}, {}])
def test_argumento_ausente_lista_os_campos_presentes(conversa, args):
    antes = autorizados()
    conversa.pedir_visitante(**args)

    [pendencia] = conversa.pendentes
    assert pendencia.detalhes == args

    conversa.responder(pendencia, True)
    assert conversa.pendentes == []
    assert autorizados() == antes


def test_quadra_nao_gera_pendencia(conversa):
    conversa.dizer(
        "Reserve a quadra",
        transferir("reservas"),
        chamada("reservar_area", area="quadra", data="2031-05-10"),
        texto("Reservada."),
    )
    assert conversa.pendentes == []
