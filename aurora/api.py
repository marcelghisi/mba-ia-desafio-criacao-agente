"""API do assistente, conforme o contrato do enunciado."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from google.adk.models import BaseLlm
from pydantic import BaseModel, StrictBool, StringConstraints

from aurora import banco, reservas, visitantes
from aurora.confirmacoes import Pendencia
from aurora.execucao import (
    Atendimento,
    ConfirmacaoNaoPendente,
    Resposta,
    SessaoInexistente,
)
from aurora.falhas import FalhaDoModelo

_ERROS: dict[type[Exception], tuple[int, str]] = {
    SessaoInexistente: (404, "Sessão não encontrada."),
    ConfirmacaoNaoPendente: (
        409,
        "Não existe confirmação pendente com esse id nesta sessão.",
    ),
    FalhaDoModelo: (
        503,
        "O assistente está indisponível no momento. Tente novamente.",
    ),
}


class NovaSessao(BaseModel):
    apartamento: str


class SessaoCriada(BaseModel):
    session_id: str


class Mensagem(BaseModel):
    texto: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class RespostaDeConfirmacao(BaseModel):
    id: str
    # invariant: só o booleano JSON aprova. "true", "sim" e 1 são recusados
    # antes de chegar à pendência (Garantia 1).
    confirmado: StrictBool


class RespostaDaConversa(BaseModel):
    resposta: str
    confirmacoes_pendentes: list[Pendencia]


def _atendimento(request: Request) -> Atendimento:
    return request.app.state.atendimento


AtendimentoAtual = Annotated[Atendimento, Depends(_atendimento)]


def _apartamento_existe(numero: str) -> bool:
    with banco.leitura() as conexao:
        linha = conexao.execute(
            "SELECT 1 FROM apartamentos WHERE numero = ?", (numero,)
        ).fetchone()
    return linha is not None


async def _responder_erro(request: Request, erro: Exception) -> JSONResponse:
    status, detalhe = _ERROS[type(erro)]
    return JSONResponse({"detail": detalhe}, status_code=status)


def _conversa(resposta: Resposta) -> RespostaDaConversa:
    return RespostaDaConversa(
        resposta=resposta.texto, confirmacoes_pendentes=resposta.pendentes
    )


def criar_app(modelo: BaseLlm | None = None) -> FastAPI:
    """Monta a API; `modelo` substitui o Gemini nos testes."""

    @asynccontextmanager
    async def ciclo_de_vida(app: FastAPI) -> AsyncIterator[None]:
        # why: tudo que toca o disco fica aqui, e não na importação. Um banco de
        # outra versão impede a subida, com a instrução de restaurar.
        await run_in_threadpool(banco.preparar)
        app.state.atendimento = Atendimento(modelo)
        yield

    app = FastAPI(title="Residencial Aurora", lifespan=ciclo_de_vida)
    # why: qualquer outra exceção é defeito nosso e continua sendo 500.
    for tipo in _ERROS:
        app.add_exception_handler(tipo, _responder_erro)

    @app.post("/sessoes", status_code=201)
    async def criar_sessao(
        corpo: NovaSessao, atendimento: AtendimentoAtual
    ) -> SessaoCriada:
        if not await run_in_threadpool(_apartamento_existe, corpo.apartamento):
            raise HTTPException(422, "Apartamento não encontrado.")
        return SessaoCriada(
            session_id=await atendimento.criar_sessao(corpo.apartamento)
        )

    @app.post("/sessoes/{session_id}/mensagens")
    async def enviar_mensagem(
        session_id: str, corpo: Mensagem, atendimento: AtendimentoAtual
    ) -> RespostaDaConversa:
        return _conversa(await atendimento.enviar(session_id, corpo.texto))

    @app.post("/sessoes/{session_id}/confirmacoes")
    async def responder_confirmacao(
        session_id: str, corpo: RespostaDeConfirmacao, atendimento: AtendimentoAtual
    ) -> RespostaDaConversa:
        return _conversa(
            await atendimento.confirmar(session_id, corpo.id, corpo.confirmado)
        )

    @app.get("/sessoes/{session_id}/eventos")
    async def listar_eventos(
        session_id: str, atendimento: AtendimentoAtual
    ) -> list[dict[str, Any]]:
        return [
            evento.model_dump(mode="json", by_alias=True, exclude_none=True)
            for evento in await atendimento.eventos(session_id)
        ]

    # why: verificação do avaliador. Lê o banco direto, sem passar pelo modelo.
    @app.get("/apartamentos/{numero}/reservas")
    def listar_reservas(numero: str) -> list[reservas.Reserva]:
        return reservas.listar_do_apartamento(numero)

    @app.get("/apartamentos/{numero}/visitantes")
    def listar_visitantes(numero: str) -> list[visitantes.Visitante]:
        return visitantes.listar_do_apartamento(numero)

    return app


app = criar_app()
