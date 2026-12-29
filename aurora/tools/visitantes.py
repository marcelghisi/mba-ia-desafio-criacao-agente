"""Tools do agente de visitantes."""

from dataclasses import asdict
from typing import Any

from google.adk.tools import FunctionTool, ToolContext

from aurora import visitantes
from aurora.tools import comum


def _validar_nome(nome: Any) -> str:
    if isinstance(nome, str) and nome.strip():
        return nome.strip()
    raise comum.DadosInvalidos("falta o nome do visitante")


def listar_meus_visitantes(tool_context: ToolContext) -> dict[str, Any]:
    """Lista os visitantes autorizados pelo apartamento desta conversa."""
    apartamento = comum.apartamento_da_sessao(tool_context)
    return comum.resultado(
        comum.CONSULTA_OK,
        visitantes=[asdict(v) for v in visitantes.listar_do_apartamento(apartamento)],
    )


def autorizar_visitante(
    nome: str, data: str, tool_context: ToolContext
) -> dict[str, Any]:
    """Autoriza a entrada de um visitante para o apartamento desta conversa.

    Args:
        nome: nome do visitante.
        data: data da visita no formato AAAA-MM-DD.
    """
    try:
        nome = _validar_nome(nome)
        data = comum.validar_data(data)
    except comum.DadosInvalidos as erro:
        return comum.dados_invalidos(erro)

    # invariant: segunda barreira. Mesmo que o ADK execute a tool sem passar
    # pela confirmação, nenhuma autorização é gravada (Garantia 1).
    if not comum.foi_confirmada(tool_context):
        return comum.resultado(comum.NAO_CONFIRMADA, nome=nome, data=data)

    visitante = visitantes.autorizar(
        comum.apartamento_da_sessao(tool_context),
        nome,
        data,
        **comum.origem_da_chamada(tool_context),
    )
    return comum.resultado("autorizado", **asdict(visitante))


TOOLS = [
    FunctionTool(listar_meus_visitantes),
    FunctionTool(autorizar_visitante, require_confirmation=True),
]
