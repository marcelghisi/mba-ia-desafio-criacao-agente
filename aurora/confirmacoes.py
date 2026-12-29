"""Confirmações pendentes, calculadas dos eventos gravados na sessão.

Nada aqui guarda estado: depois de um reinício, a lista sai igual dos eventos.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from google.adk.events import Event
from google.genai import types

from aurora import reservas

# why: o ADK só expõe este nome em um módulo privado.
CHAMADA_DE_CONFIRMACAO = "adk_request_confirmation"

_CAMPOS_POR_ACAO = {
    "reservar_area": ("area", "data"),
    "autorizar_visitante": ("nome", "data"),
}


@dataclass(frozen=True)
class Pendencia:
    id: str
    acao: str
    detalhes: dict[str, Any]


def pendentes(eventos: Iterable[Event]) -> list[Pendencia]:
    """Pedidos de confirmação ainda sem resposta, na ordem em que surgiram."""
    pedidos: dict[str, types.FunctionCall] = {}
    respondidos: set[str] = set()
    for evento in eventos:
        for chamada in evento.get_function_calls():
            if chamada.name == CHAMADA_DE_CONFIRMACAO and chamada.id:
                pedidos[chamada.id] = chamada
        for resposta in evento.get_function_responses():
            if resposta.name == CHAMADA_DE_CONFIRMACAO and resposta.id:
                respondidos.add(resposta.id)
    return [
        _descrever(id_, chamada)
        for id_, chamada in pedidos.items()
        if id_ not in respondidos
    ]


def _descrever(id_: str, chamada: types.FunctionCall) -> Pendencia:
    original = (chamada.args or {}).get("originalFunctionCall") or {}
    acao = original.get("name") or ""
    # why: o modelo pode omitir um argumento, e o ADK abre a confirmação mesmo
    # assim. A lista mostra o que existe; a tool recusa o pedido se aprovado.
    argumentos = original.get("args") or {}
    detalhes = {
        campo: argumentos[campo]
        for campo in _CAMPOS_POR_ACAO.get(acao, ())
        if campo in argumentos
    }
    if acao == "reservar_area":
        taxa = _taxa(detalhes.get("area"))
        if taxa is not None:
            detalhes["taxa"] = taxa
    return Pendencia(id_, acao, detalhes)


def _taxa(area: Any) -> float | None:
    # invariant: a taxa mostrada ao morador vem do banco, nunca do modelo.
    return next((a.taxa for a in reservas.listar_areas() if a.id == area), None)


def montar_resposta(id_: str, confirmado: bool) -> types.Content:
    """Mensagem com que o Runner retoma ou nega o pedido de confirmação `id_`."""
    # hazard: o ADK não recusa um id já respondido ou inexistente. Quem chama
    # precisa conferir antes que o id está em `pendentes`.
    return types.Content(
        role="user",
        parts=[
            types.Part(
                function_response=types.FunctionResponse(
                    id=id_,
                    name=CHAMADA_DE_CONFIRMACAO,
                    response={"confirmed": confirmado},
                )
            )
        ],
    )
