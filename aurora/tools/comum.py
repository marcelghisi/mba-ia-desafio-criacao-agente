"""O que as tools compartilham: sessão, validação e formato dos resultados."""

import re
from datetime import date
from typing import Any

from google.adk.tools import ToolContext

CONSULTA_OK = "ok"
DADOS_INVALIDOS = "dados_invalidos"
NAO_CONFIRMADA = "nao_confirmada"

_FORMATO_DATA = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class DadosInvalidos(ValueError):
    """Argumento que o modelo enviou e a tool não aceita."""


def apartamento_da_sessao(tool_context: ToolContext) -> str:
    # invariant: única origem do apartamento. Ele é gravado na criação da
    # sessão; nenhuma tool o recebe como argumento (Garantia 2).
    return tool_context.state["apartamento"]


def origem_da_chamada(tool_context: ToolContext) -> dict[str, str]:
    return {
        "sessao_id": tool_context.session.id,
        "chamada_id": tool_context.function_call_id,
    }


def foi_confirmada(tool_context: ToolContext) -> bool:
    confirmacao = tool_context.tool_confirmation
    return confirmacao is not None and confirmacao.confirmed is True


def validar_data(data: Any) -> str:
    # why: date.fromisoformat também aceita formatos como 20300420, que
    # passariam por outra data no índice único.
    if isinstance(data, str) and _FORMATO_DATA.fullmatch(data):
        try:
            date.fromisoformat(data)
            return data
        except ValueError:
            pass
    raise DadosInvalidos("a data precisa existir e estar no formato AAAA-MM-DD")


def resultado(status: str, **campos: Any) -> dict[str, Any]:
    return {"status": status, **campos}


def dados_invalidos(erro: DadosInvalidos) -> dict[str, Any]:
    return resultado(DADOS_INVALIDOS, motivo=str(erro))
