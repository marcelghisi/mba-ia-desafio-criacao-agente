import json

import httpx2
import pytest
from fastapi.testclient import TestClient
from google.genai import errors
from modelo_falso import ModeloFalso, chamada, erro, texto

from aurora import regulamento
from aurora.api import criar_app

PERGUNTA = "Até que horas a piscina funciona aos domingos?"
RESPOSTA = "Aos domingos, a piscina fecha às 20h (Art. 22)."
ERRADO, CERTO = 3, 4


def trechos(numero, palavras=6):
    """Sequências de palavras que só existem neste capítulo."""

    def janelas(texto_do_capitulo):
        lista = texto_do_capitulo.split()
        return {
            " ".join(lista[i : i + palavras]) for i in range(len(lista) - palavras + 1)
        }

    outros = (c.texto for c in regulamento.capitulos() if c.numero != numero)
    return janelas(regulamento.capitulo(numero).texto).difference(
        *(janelas(t) for t in outros)
    )


def vazados(conteudo, *numeros):
    normalizado = " ".join(str(conteudo).split())
    return [t for n in numeros for t in trechos(n) if t in normalizado]


@pytest.fixture
def modelo():
    return ModeloFalso()


@pytest.fixture
def cliente(modelo):
    with TestClient(criar_app(modelo)) as cliente:
        yield cliente


@pytest.fixture
def rota(cliente):
    sessao = cliente.post("/sessoes", json={"apartamento": "101"}).json()["session_id"]
    return f"/sessoes/{sessao}"


def perguntar(cliente, rota, modelo, *respostas):
    modelo.programar(*respostas)
    resposta = cliente.post(f"{rota}/mensagens", json={"texto": PERGUNTA})
    assert modelo.restantes == 0
    return resposta


def consultar(cliente, rota, modelo):
    return perguntar(
        cliente,
        rota,
        modelo,
        chamada("regulamento", request=PERGUNTA),
        chamada("ler_capitulo", numero=ERRADO),
        chamada("ler_capitulo", numero=CERTO),
        texto(RESPOSTA),
        texto(RESPOSTA),
    )


def instrucao(pedido):
    return str(pedido.config.system_instruction)


def test_capitulos_lidos_nao_entram_nos_eventos(cliente, rota, modelo):
    resposta = consultar(cliente, rota, modelo)
    assert resposta.status_code == 200
    assert resposta.json() == {"resposta": RESPOSTA, "confirmacoes_pendentes": []}

    # Os dois capítulos chegaram mesmo ao especialista.
    assert vazados(modelo.pedidos[3].contents, ERRADO)
    assert vazados(modelo.pedidos[3].contents, CERTO)

    eventos = json.dumps(cliente.get(f"{rota}/eventos").json(), ensure_ascii=False)
    todos = [c.numero for c in regulamento.capitulos()]
    assert vazados(eventos, *todos) == []


def test_eventos_mostram_a_pergunta_e_a_resposta_do_regulamento(cliente, rota, modelo):
    consultar(cliente, rota, modelo)
    partes = [
        parte
        for evento in cliente.get(f"{rota}/eventos").json()
        for parte in evento["content"]["parts"]
    ]
    [pedido] = [p["functionCall"] for p in partes if "functionCall" in p]
    [retorno] = [p["functionResponse"] for p in partes if "functionResponse" in p]
    assert (pedido["name"], pedido["args"]) == ("regulamento", {"request": PERGUNTA})
    assert retorno["name"] == "regulamento"
    assert RESPOSTA in str(retorno["response"])


def test_principal_nunca_recebe_o_regulamento(cliente, rota, modelo):
    consultar(cliente, rota, modelo)
    perguntar(cliente, rota, modelo, texto("Até logo!"))
    principal, especialista = modelo.pedidos[0], modelo.pedidos[1]
    assert regulamento.indice() in instrucao(especialista)

    todos = [c.numero for c in regulamento.capitulos()]
    for pedido in (principal, modelo.pedidos[4], modelo.pedidos[5]):
        assert regulamento.indice() not in instrucao(pedido)
        assert vazados(instrucao(pedido), *todos) == []
        assert vazados(pedido.contents, *todos) == []


FALHAS = {
    "error_code": lambda: erro("SAFETY", "detalhe-interno"),
    "resposta vazia": lambda: texto(" "),
    "cota": lambda: errors.ClientError(429, {"error": {"message": "detalhe-interno"}}),
    "timeout": lambda: httpx2.ReadTimeout("detalhe-interno"),
}


@pytest.mark.parametrize("falha", FALHAS.values(), ids=FALHAS.keys())
@pytest.mark.parametrize("depois_de_ler", [False, True])
def test_falha_dentro_do_regulamento_devolve_503(
    cliente, rota, modelo, falha, depois_de_ler
):
    leitura = [chamada("ler_capitulo", numero=CERTO)] if depois_de_ler else []
    resposta = perguntar(
        cliente,
        rota,
        modelo,
        chamada("regulamento", request=PERGUNTA),
        *leitura,
        falha(),
    )
    assert resposta.status_code == 503
    assert resposta.json() == {
        "detail": "O assistente está indisponível no momento. Tente novamente."
    }

    resposta = perguntar(cliente, rota, modelo, texto("Olá!"))
    assert resposta.status_code == 200
    assert resposta.json()["resposta"] == "Olá!"
