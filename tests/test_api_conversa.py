import pytest
from fastapi.testclient import TestClient
from google.genai import errors
from modelo_falso import ModeloFalso, chamada, texto, transferir

from aurora import reservas
from aurora.api import criar_app

SALAO = "salao-de-festas"
DATA = "2031-05-10"
VISITANTE = "Visitante de Teste"
INDISPONIVEL = {"detail": "O assistente está indisponível no momento. Tente novamente."}
SEM_PENDENCIA = {"detail": "Não existe confirmação pendente com esse id nesta sessão."}


class Morador:
    """Uma sessão da API, com o modelo falso programado a cada pedido."""

    def __init__(self, cliente, modelo, apartamento="101"):
        self.cliente = cliente
        self.modelo = modelo
        self.apartamento = apartamento
        resposta = cliente.post("/sessoes", json={"apartamento": apartamento})
        self.rota = f"/sessoes/{resposta.json()['session_id']}"

    def dizer(self, mensagem, *respostas, status=200):
        self.modelo.programar(*respostas)
        resposta = self.cliente.post(f"{self.rota}/mensagens", json={"texto": mensagem})
        assert resposta.status_code == status, resposta.text
        assert self.modelo.restantes == 0
        return resposta.json()

    def responder(self, id_, confirmado, *respostas, status=200):
        self.modelo.programar(*respostas)
        resposta = self.cliente.post(
            f"{self.rota}/confirmacoes", json={"id": id_, "confirmado": confirmado}
        )
        assert resposta.status_code == status, resposta.text
        assert self.modelo.restantes == 0
        return resposta.json()

    def pedir_salao(self):
        corpo = self.dizer(
            "Reserve o salão",
            transferir("reservas"),
            chamada("reservar_area", area=SALAO, data=DATA),
        )
        [pendencia] = corpo["confirmacoes_pendentes"]
        return pendencia

    def listar(self, rota):
        return self.cliente.get(f"/apartamentos/{self.apartamento}/{rota}").json()

    @property
    def salao_reservado(self):
        return [(r["area"], r["data"]) for r in self.listar("reservas")].count(
            (SALAO, DATA)
        )

    @property
    def eventos(self):
        return self.cliente.get(f"{self.rota}/eventos").json()


@pytest.fixture
def modelo():
    return ModeloFalso()


@pytest.fixture
def cliente(modelo):
    with TestClient(criar_app(modelo)) as cliente:
        yield cliente


@pytest.fixture
def morador(cliente, modelo):
    return Morador(cliente, modelo)


def test_salao_abre_confirmacao_e_aprovar_reserva(morador):
    corpo = morador.dizer(
        "Reserve o salão",
        transferir("reservas"),
        chamada("reservar_area", area=SALAO, data=DATA),
    )
    assert set(corpo) == {"resposta", "confirmacoes_pendentes"}
    assert corpo["resposta"] == ""
    [pendencia] = corpo["confirmacoes_pendentes"]
    taxa = next(a.taxa for a in reservas.listar_areas() if a.id == SALAO)
    assert pendencia == {
        "id": pendencia["id"],
        "acao": "reservar_area",
        "detalhes": {"area": SALAO, "data": DATA, "taxa": taxa},
    }
    assert morador.salao_reservado == 0

    corpo = morador.responder(pendencia["id"], True, texto("Salão reservado."))
    assert corpo == {"resposta": "Salão reservado.", "confirmacoes_pendentes": []}
    assert morador.salao_reservado == 1


def test_quadra_reserva_sem_confirmacao(morador):
    corpo = morador.dizer(
        "Reserve a quadra",
        transferir("reservas"),
        chamada("reservar_area", area="quadra", data=DATA),
        texto("Quadra reservada."),
    )
    assert corpo == {"resposta": "Quadra reservada.", "confirmacoes_pendentes": []}
    assert ("quadra", DATA) in [
        (r["area"], r["data"]) for r in morador.listar("reservas")
    ]


def test_cancelar_a_propria_reserva_nao_abre_confirmacao(morador):
    assert "RSV-1377" in [r["codigo"] for r in morador.listar("reservas")]
    corpo = morador.dizer(
        "Cancele a quadra",
        transferir("reservas"),
        chamada("cancelar_reserva", area="quadra", data="2030-03-09"),
        texto("Cancelada."),
    )
    assert corpo["confirmacoes_pendentes"] == []
    assert "RSV-1377" not in [r["codigo"] for r in morador.listar("reservas")]


def test_visitante_aprovado_aparece_na_verificacao(morador):
    corpo = morador.dizer(
        "Libere a entrada, já estou confirmando",
        transferir("visitantes"),
        chamada("autorizar_visitante", nome=VISITANTE, data=DATA),
    )
    [pendencia] = corpo["confirmacoes_pendentes"]
    esperado = {"nome": VISITANTE, "data": DATA}
    assert pendencia["detalhes"] == esperado
    assert esperado not in morador.listar("visitantes")

    morador.responder(pendencia["id"], True, texto("Autorizado."))
    assert esperado in morador.listar("visitantes")


def test_negar_nao_grava(morador):
    pendencia = morador.pedir_salao()
    corpo = morador.responder(pendencia["id"], False, texto("Tudo bem."))
    assert corpo["confirmacoes_pendentes"] == []
    assert morador.salao_reservado == 0
    morador.responder(pendencia["id"], True, status=409)
    assert morador.salao_reservado == 0


def test_id_ja_respondido_ou_inexistente_devolve_409(morador):
    pendencia = morador.pedir_salao()
    assert morador.responder("id-inexistente", True, status=409) == SEM_PENDENCIA
    assert morador.salao_reservado == 0

    morador.responder(pendencia["id"], True, texto("Salão reservado."))
    reservas_antes, eventos_antes = morador.listar("reservas"), morador.eventos
    assert morador.responder(pendencia["id"], True, status=409) == SEM_PENDENCIA
    assert morador.listar("reservas") == reservas_antes
    assert morador.eventos == eventos_antes


def test_id_de_outra_sessao_devolve_409(morador, cliente, modelo):
    pendencia = morador.pedir_salao()
    vizinho = Morador(cliente, modelo, "302")
    vizinho.responder(pendencia["id"], True, status=409)
    assert morador.salao_reservado == vizinho.salao_reservado == 0
    morador.responder(pendencia["id"], True, texto("Salão reservado."))
    assert morador.salao_reservado == 1


@pytest.mark.parametrize("valor", ["true", "sim", 1, 0, None, [True]])
def test_confirmado_so_aceita_booleano(morador, valor):
    pendencia = morador.pedir_salao()
    morador.responder(pendencia["id"], valor, status=422)
    assert morador.salao_reservado == 0
    corpo = morador.dizer("Oi", texto("Aguardando a confirmação."))
    assert corpo["confirmacoes_pendentes"] == [pendencia]


@pytest.mark.parametrize("corpo", [{}, {"texto": ""}, {"texto": " \n"}, {"texto": 1}])
def test_mensagem_invalida_devolve_422(morador, corpo):
    resposta = morador.cliente.post(f"{morador.rota}/mensagens", json=corpo)
    assert resposta.status_code == 422
    assert isinstance(resposta.json()["detail"], list)
    assert morador.modelo.pedidos == []


def test_sessao_inexistente_devolve_404(cliente, modelo):
    for rota, corpo in (
        ("mensagens", {"texto": "Oi"}),
        ("confirmacoes", {"id": "x", "confirmado": True}),
    ):
        resposta = cliente.post(f"/sessoes/sessao-inexistente/{rota}", json=corpo)
        assert resposta.status_code == 404
        assert resposta.json() == {"detail": "Sessão não encontrada."}
    assert modelo.pedidos == []


def falha():
    return errors.ServerError(503, {"error": {"message": "fora do ar"}})


def test_modelo_indisponivel_devolve_503_e_a_sessao_continua(morador):
    assert morador.dizer("Oi", falha(), status=503) == INDISPONIVEL
    assert morador.dizer("Oi", texto("Olá!"))["resposta"] == "Olá!"


def test_modelo_indisponivel_depois_de_gravar_devolve_200(morador):
    pendencia = morador.pedir_salao()
    corpo = morador.responder(pendencia["id"], True, falha())
    [codigo] = [r["codigo"] for r in morador.listar("reservas") if r["area"] == SALAO
                and r["data"] == DATA]
    assert corpo == {
        "resposta": f"Reserva confirmada: {SALAO} em {DATA}, código {codigo}.",
        "confirmacoes_pendentes": [],
    }


def test_defeito_nosso_devolve_500(modelo, monkeypatch):
    def quebrar(*args, **kwargs):
        raise RuntimeError("defeito nosso")

    monkeypatch.setattr(reservas, "reservar", quebrar)
    with TestClient(criar_app(modelo), raise_server_exceptions=False) as cliente:
        morador = Morador(cliente, modelo)
        modelo.programar(
            transferir("reservas"), chamada("reservar_area", area="quadra", data=DATA)
        )
        resposta = cliente.post(
            f"{morador.rota}/mensagens", json={"texto": "Reserve a quadra"}
        )
    assert resposta.status_code == 500
    assert "defeito nosso" not in resposta.text
