"""Modelo com respostas programadas, para testar sem chamar o Gemini."""

from google.adk.models import BaseLlm, LlmResponse
from google.genai import types
from pydantic import PrivateAttr


def _do_modelo(*partes):
    return LlmResponse(content=types.Content(role="model", parts=list(partes)))


def texto(conteudo):
    return _do_modelo(types.Part(text=conteudo))


def chamada(nome, /, **args):
    return chamadas((nome, args))


def chamadas(*pedidos):
    """Várias chamadas de função na mesma resposta do modelo."""
    return _do_modelo(
        *(
            types.Part(function_call=types.FunctionCall(name=nome, args=args))
            for nome, args in pedidos
        )
    )


def transferir(agente):
    return chamada("transfer_to_agent", agent_name=agente)


def erro(codigo, mensagem="falha programada"):
    return LlmResponse(error_code=codigo, error_message=mensagem)


def eco(pedido):
    """Repete ao morador tudo o que as tools entregaram ao modelo."""
    retornos = [
        str(parte.function_response.response)
        for conteudo in pedido.contents
        for parte in conteudo.parts or []
        if parte.function_response
    ]
    return texto("\n".join(retornos))


class ModeloFalso(BaseLlm):
    """Entrega as respostas na ordem.

    Uma exceção programada é levantada, e uma função recebe o pedido e devolve
    a resposta.
    """

    model: str = "modelo-falso"
    _respostas: list = PrivateAttr(default_factory=list)
    _pedidos: list = PrivateAttr(default_factory=list)

    def __init__(self, *respostas):
        super().__init__()
        self.programar(*respostas)

    def programar(self, *respostas):
        self._respostas.extend(respostas)

    @property
    def pedidos(self):
        return self._pedidos

    @property
    def restantes(self):
        return len(self._respostas)

    async def generate_content_async(self, llm_request, stream=False):
        self._pedidos.append(llm_request)
        if not self._respostas:
            raise AssertionError("o modelo falso ficou sem respostas programadas")
        resposta = self._respostas.pop(0)
        if isinstance(resposta, BaseException):
            raise resposta
        if callable(resposta):
            resposta = resposta(llm_request)
        yield resposta
