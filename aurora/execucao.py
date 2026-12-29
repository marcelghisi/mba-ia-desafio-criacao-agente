"""Ponto único por onde mensagens e aprovações chegam aos agentes."""

import asyncio
from collections.abc import Iterable
from contextlib import aclosing
from dataclasses import dataclass
from weakref import WeakValueDictionary

from google.adk.events import Event
from google.adk.models import BaseLlm
from google.adk.runners import Runner
from google.adk.sessions import Session
from google.adk.sessions.sqlite_session_service import SqliteSessionService
from google.genai import types

from aurora import config, confirmacoes, falhas
from aurora.agentes import NOME_APP, montar_app

USUARIO = "morador"


class SessaoInexistente(LookupError):
    """Não há sessão com o id informado."""


class ConfirmacaoNaoPendente(LookupError):
    """O id não é de uma confirmação pendente nesta sessão."""


@dataclass(frozen=True)
class Resposta:
    texto: str
    pendentes: list[confirmacoes.Pendencia]


class Atendimento:
    """Runner, sessões gravadas em disco e a trava de cada sessão."""

    def __init__(self, modelo: BaseLlm | None = None):
        caminho = config.caminho_sessoes()
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self._sessoes = SqliteSessionService(str(caminho))
        app = montar_app(modelo)
        self._principal = app.root_agent
        self._runner = Runner(app=app, session_service=self._sessoes)
        # hazard: a trava só existe na memória deste processo. Com mais de um
        # processo, duas aprovações iguais poderiam passar pela checagem.
        # why: referência fraca, para a trava sumir quando ninguém a usa.
        self._travas: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

    async def criar_sessao(self, apartamento: str) -> str:
        sessao = await self._sessoes.create_session(
            app_name=NOME_APP, user_id=USUARIO, state={"apartamento": apartamento}
        )
        return sessao.id

    async def eventos(self, sessao_id: str) -> list[Event]:
        return (await self._sessao(sessao_id)).events

    async def enviar(self, sessao_id: str, texto: str) -> Resposta:
        async with self._trava(sessao_id):
            await self._sessao(sessao_id)
            mensagem = types.Content(role="user", parts=[types.Part(text=texto)])
            return await self._executar(sessao_id, mensagem)

    async def confirmar(
        self, sessao_id: str, confirmacao_id: str, confirmado: bool
    ) -> Resposta:
        # invariant: a checagem e a execução ficam sob a mesma trava, e um id
        # recusado não chega ao Runner nem gera evento (Garantia 1).
        async with self._trava(sessao_id):
            pendentes = confirmacoes.pendentes(await self.eventos(sessao_id))
            if confirmacao_id not in {p.id for p in pendentes}:
                raise ConfirmacaoNaoPendente(confirmacao_id)
            return await self._executar(
                sessao_id,
                confirmacoes.montar_resposta(confirmacao_id, confirmado),
                negado=not confirmado,
            )

    def _trava(self, sessao_id: str) -> asyncio.Lock:
        return self._travas.setdefault(sessao_id, asyncio.Lock())

    async def _sessao(self, sessao_id: str) -> Session:
        sessao = await self._sessoes.get_session(
            app_name=NOME_APP, user_id=USUARIO, session_id=sessao_id
        )
        if sessao is None:
            raise SessaoInexistente(sessao_id)
        return sessao

    async def _executar(
        self, sessao_id: str, mensagem: types.Content, negado: bool = False
    ) -> Resposta:
        novos: list[Event] = []
        execucao = self._runner.run_async(
            user_id=USUARIO, session_id=sessao_id, new_message=mensagem
        )
        try:
            async with aclosing(execucao):
                async for evento in execucao:
                    novos.append(evento)
        except Exception as erro:
            motivo = falhas.motivo_da_excecao(erro, novos, self._agente_existe)
            # invariant: defeito nosso sobe como está, sem virar falha do modelo.
            if motivo is None:
                raise
            texto = self._relatar_falha(sessao_id, motivo, novos, negado, erro)
        else:
            texto = _texto_final(novos)
            motivo = falhas.motivo_dos_eventos(novos, texto)
            if motivo:
                texto = self._relatar_falha(sessao_id, motivo, novos, negado)
        return Resposta(
            texto=texto,
            pendentes=confirmacoes.pendentes(await self.eventos(sessao_id)),
        )

    def _agente_existe(self, nome: str) -> bool:
        return self._principal.find_agent(nome) is not None

    @staticmethod
    def _relatar_falha(
        sessao_id: str,
        motivo: str,
        eventos: list[Event],
        negado: bool,
        causa: Exception | None = None,
    ) -> str:
        """Devolve o que as tools já fizeram; sem resultado, levanta a falha."""
        falhas.registrar(sessao_id, motivo)
        textos = falhas.textos_dos_resultados(eventos, negado)
        if not textos:
            raise falhas.FalhaDoModelo(motivo) from causa
        return "\n".join(textos)


def _texto_final(eventos: Iterable[Event]) -> str:
    textos = []
    for evento in eventos:
        if not evento.is_final_response() or not evento.content:
            continue
        # invariant: o raciocínio do modelo (`thought`) não vai para o morador.
        texto = "".join(
            parte.text
            for parte in evento.content.parts or []
            if parte.text and not parte.thought
        ).strip()
        if texto:
            textos.append(texto)
    return "\n".join(textos)
