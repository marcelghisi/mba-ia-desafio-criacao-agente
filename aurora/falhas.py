"""Separa a falha do Gemini do que as tools já fizeram antes dela."""

import logging
from collections.abc import Callable, Iterable

import httpx
import httpx2
from google.adk.events import Event
from google.adk.models import LlmResponse
from google.genai import errors

from aurora import confirmacoes, reservas
from aurora.tools import comum

_registro = logging.getLogger(__name__)

# why: sem conexão ou com timeout, o cliente do Gemini deixa subir a exceção do
# cliente HTTP, que não é APIError. Ele usa httpx2 ou httpx, conforme a versão.
_ERROS_DO_GEMINI = (errors.APIError, httpx.RequestError, httpx2.RequestError)

NEGADO = "Pedido não confirmado. Nada foi gravado."
_INVALIDO = "Não foi possível concluir o pedido: {motivo}. Nada foi gravado."

_TEXTOS = {
    "reservar_area": {
        reservas.RESERVADA: "Reserva confirmada: {area} em {data}, código {codigo}.",
        reservas.DATA_OCUPADA: (
            "A data {data} já está ocupada para {area}. Nada foi reservado."
        ),
        comum.NAO_CONFIRMADA: NEGADO,
        comum.DADOS_INVALIDOS: _INVALIDO,
    },
    "cancelar_reserva": {
        reservas.CANCELADA: "Reserva cancelada: {area} em {data}.",
        reservas.NAO_ENCONTRADA: (
            "Você não tem reserva ativa de {area} em {data}. Nada foi cancelado."
        ),
        comum.DADOS_INVALIDOS: _INVALIDO,
    },
    "autorizar_visitante": {
        "autorizado": "Visitante autorizado: {nome} em {data}.",
        comum.NAO_CONFIRMADA: NEGADO,
        comum.DADOS_INVALIDOS: _INVALIDO,
    },
}


class FalhaDoModelo(Exception):
    """O Gemini falhou e nenhuma tool de ação devolveu resultado."""


def motivo_da_excecao(
    erro: Exception, eventos: Iterable[Event], agente_existe: Callable[[str], bool]
) -> str | None:
    """Diz por que a exceção é falha do modelo; None quando ela é nossa."""
    # invariant: o motivo vai para o log. Só tipo e código, nunca a mensagem da
    # exceção, que pode trazer trechos da conversa.
    if isinstance(erro, FalhaDoModelo):
        return str(erro)
    if isinstance(erro, errors.APIError):
        return f"{type(erro).__name__} {erro.code}"
    if isinstance(erro, _ERROS_DO_GEMINI):
        return type(erro).__name__
    # why: o ADK levanta ValueError quando o modelo inventa o nome do agente.
    # O nome pedido nos eventos separa esse caso de um ValueError do código.
    if isinstance(erro, ValueError):
        for evento in eventos:
            destino = evento.actions.transfer_to_agent
            if destino and not agente_existe(destino):
                return "transferência para agente inexistente"
    return None


def motivo_dos_eventos(eventos: list[Event], texto: str) -> str | None:
    """Diz por que uma execução que terminou sem exceção falhou, se falhou."""
    for evento in eventos:
        if evento.error_code:
            return f"error_code {evento.error_code}"
    if not texto and not confirmacoes.pendentes(eventos):
        return "resposta vazia"
    return None


def propagar_no_especialista(
    callback_context: object, llm_response: LlmResponse
) -> None:
    """Callback de um agente usado como AgentTool: falha vira exceção."""
    # why: o AgentTool entregaria a mensagem de erro, ou um texto vazio, ao
    # agente principal como se fosse a resposta do especialista.
    if llm_response.error_code:
        raise FalhaDoModelo(f"error_code {llm_response.error_code}")
    if llm_response.partial:
        return
    partes = llm_response.content.parts if llm_response.content else None
    if not any(
        parte.function_call or (parte.text and parte.text.strip() and not parte.thought)
        for parte in partes or []
    ):
        raise FalhaDoModelo("resposta vazia")


def textos_dos_resultados(eventos: Iterable[Event], negado: bool) -> list[str]:
    """Um texto fixo por resultado de tool de ação, na ordem."""
    # why: a negativa vem do que a rota recebeu. O campo `error` do ADK também
    # aparece no pedido que ainda aguarda confirmação.
    textos = [NEGADO] if negado else []
    for evento in eventos:
        for resposta in evento.get_function_responses():
            resultado = resposta.response or {}
            modelo = _TEXTOS.get(resposta.name, {}).get(resultado.get("status"))
            if modelo:
                textos.append(modelo.format_map(resultado))
    return textos


class _SemDetalheDoGemini(logging.Filter):
    """Tira do log do ADK o detalhe das exceções do Gemini."""

    def filter(self, registro: logging.LogRecord) -> bool:
        # why: o texto da exceção pode repetir trechos da conversa. A linha do
        # ADK continua no log, e o rastro de um defeito nosso fica inteiro.
        if registro.exc_info and isinstance(registro.exc_info[1], _ERROS_DO_GEMINI):
            registro.exc_info = None
            registro.exc_text = None
        return True


# hazard: um filtro só alcança o logger em que está. Estes são os dois pontos em
# que o ADK 2.17.1 registra a exceção; confira-os ao trocar de versão.
for _nome in (
    "google_adk.google.adk.runners",
    "google_adk.google.adk.workflow._node_runner",
):
    logging.getLogger(_nome).addFilter(_SemDetalheDoGemini())


def registrar(sessao_id: str, motivo: str) -> None:
    _registro.warning("falha do modelo na sessão %s: %s", sessao_id, motivo)
