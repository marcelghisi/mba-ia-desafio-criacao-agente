"""API do assistente, conforme o contrato do enunciado."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from google.adk.models import BaseLlm
from pydantic import BaseModel

from aurora import banco, reservas, visitantes
from aurora.execucao import Atendimento, SessaoInexistente


class NovaSessao(BaseModel):
    apartamento: str


class SessaoCriada(BaseModel):
    session_id: str


def _atendimento(request: Request) -> Atendimento:
    return request.app.state.atendimento


AtendimentoAtual = Annotated[Atendimento, Depends(_atendimento)]


def _apartamento_existe(numero: str) -> bool:
    with banco.leitura() as conexao:
        linha = conexao.execute(
            "SELECT 1 FROM apartamentos WHERE numero = ?", (numero,)
        ).fetchone()
    return linha is not None


async def _sessao_inexistente(request: Request, erro: Exception) -> JSONResponse:
    return JSONResponse({"detail": "Sessão não encontrada."}, status_code=404)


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
    app.add_exception_handler(SessaoInexistente, _sessao_inexistente)

    @app.post("/sessoes", status_code=201)
    async def criar_sessao(
        corpo: NovaSessao, atendimento: AtendimentoAtual
    ) -> SessaoCriada:
        if not await run_in_threadpool(_apartamento_existe, corpo.apartamento):
            raise HTTPException(422, "Apartamento não encontrado.")
        return SessaoCriada(
            session_id=await atendimento.criar_sessao(corpo.apartamento)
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
