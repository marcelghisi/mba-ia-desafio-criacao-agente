"""Um morador que conversa pela API, para os testes de ponta a ponta."""

from modelo_falso import chamada, transferir

SALAO = "salao-de-festas"
DATA = "2031-05-10"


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

    def pedir_salao(self, data=DATA, **extras):
        corpo = self.dizer(
            "Reserve o salão",
            transferir("reservas"),
            chamada("reservar_area", area=SALAO, data=data, **extras),
        )
        [pendencia] = corpo["confirmacoes_pendentes"]
        return pendencia

    def listar(self, rota):
        return self.cliente.get(f"/apartamentos/{self.apartamento}/{rota}").json()

    def vezes_no_salao(self, data):
        return [(r["area"], r["data"]) for r in self.listar("reservas")].count(
            (SALAO, data)
        )

    @property
    def salao_reservado(self):
        return self.vezes_no_salao(DATA)

    @property
    def eventos(self):
        return self.cliente.get(f"{self.rota}/eventos").json()
