"""Tool do agente do regulamento."""

from typing import Any

from google.adk.tools import FunctionTool

from aurora import regulamento
from aurora.tools import comum


def ler_capitulo(numero: int) -> dict[str, Any]:
    """Lê o texto completo de um capítulo do regulamento interno.

    Args:
        numero: número do capítulo, como aparece no índice.
    """
    capitulo = regulamento.capitulo(numero)
    if capitulo is None:
        total = len(regulamento.capitulos())
        return comum.dados_invalidos(
            comum.DadosInvalidos(f"o capítulo precisa ser um número de 1 a {total}")
        )
    return comum.resultado(
        comum.CONSULTA_OK, numero=capitulo.numero, texto=capitulo.texto
    )


TOOLS = [FunctionTool(ler_capitulo)]
