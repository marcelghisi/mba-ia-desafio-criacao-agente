"""Tools do agente de reservas."""

from dataclasses import asdict
from typing import Any

from google.adk.tools import FunctionTool, ToolContext

from aurora import reservas
from aurora.tools import comum


def _validar_area(area: Any) -> reservas.Area:
    for conhecida in reservas.listar_areas():
        if conhecida.id == area:
            return conhecida
    raise comum.DadosInvalidos("a área não existe; use um id de listar_areas")


def listar_areas() -> dict[str, Any]:
    """Lista as áreas comuns que podem ser reservadas, com id, nome e taxa em reais."""
    return comum.resultado(
        comum.CONSULTA_OK, areas=[asdict(area) for area in reservas.listar_areas()]
    )


def consultar_disponibilidade(area: str, data: str) -> dict[str, Any]:
    """Informa se uma área está livre ou ocupada em uma data.

    Args:
        area: id da área, como aparece em listar_areas.
        data: data no formato AAAA-MM-DD.
    """
    try:
        area = _validar_area(area).id
        data = comum.validar_data(data)
    except comum.DadosInvalidos as erro:
        return comum.dados_invalidos(erro)
    return comum.resultado(
        comum.CONSULTA_OK,
        area=area,
        data=data,
        disponibilidade=reservas.disponibilidade(area, data),
    )


def listar_minhas_reservas(tool_context: ToolContext) -> dict[str, Any]:
    """Lista as reservas ativas do apartamento desta conversa."""
    apartamento = comum.apartamento_da_sessao(tool_context)
    return comum.resultado(
        comum.CONSULTA_OK,
        reservas=[asdict(r) for r in reservas.listar_do_apartamento(apartamento)],
    )


def exige_confirmacao(area: Any = None, data: Any = None, **_: Any) -> bool:
    """Diz se reservar exige a confirmação do morador: só quando há taxa."""
    # invariant: depende só da taxa. Se uma data ocupada dispensasse a
    # confirmação e vagasse antes da gravação, haveria cobrança sem aprovação.
    # why: o ADK chama esta função mais de uma vez por pedido, então ela só lê.
    try:
        comum.validar_data(data)
        return _validar_area(area).taxa > 0
    except comum.DadosInvalidos:
        return False


def reservar_area(area: str, data: str, tool_context: ToolContext) -> dict[str, Any]:
    """Reserva uma área para o apartamento desta conversa.

    Args:
        area: id da área, como aparece em listar_areas.
        data: data no formato AAAA-MM-DD.
    """
    try:
        escolhida = _validar_area(area)
        data = comum.validar_data(data)
    except comum.DadosInvalidos as erro:
        return comum.dados_invalidos(erro)

    # invariant: segunda barreira. Mesmo que o ADK execute a tool sem passar
    # pela confirmação, nada com taxa é gravado (Garantia 1).
    if escolhida.taxa > 0 and not comum.foi_confirmada(tool_context):
        return comum.resultado(comum.NAO_CONFIRMADA, area=escolhida.id, data=data)

    gravacao = reservas.reservar(
        comum.apartamento_da_sessao(tool_context),
        escolhida.id,
        data,
        **comum.origem_da_chamada(tool_context),
    )
    if gravacao.reserva is None:
        return comum.resultado(gravacao.status, area=escolhida.id, data=data)
    return comum.resultado(gravacao.status, **asdict(gravacao.reserva))


def cancelar_reserva(area: str, data: str, tool_context: ToolContext) -> dict[str, Any]:
    """Cancela uma reserva do apartamento desta conversa.

    Args:
        area: id da área, como aparece em listar_areas.
        data: data da reserva no formato AAAA-MM-DD.
    """
    try:
        area = _validar_area(area).id
        data = comum.validar_data(data)
    except comum.DadosInvalidos as erro:
        return comum.dados_invalidos(erro)
    cancelamento = reservas.cancelar(
        comum.apartamento_da_sessao(tool_context), area, data
    )
    return comum.resultado(cancelamento.status, area=area, data=data)


TOOLS = [
    FunctionTool(listar_areas),
    FunctionTool(consultar_disponibilidade),
    FunctionTool(listar_minhas_reservas),
    FunctionTool(reservar_area, require_confirmation=exige_confirmacao),
    FunctionTool(cancelar_reserva),
]
