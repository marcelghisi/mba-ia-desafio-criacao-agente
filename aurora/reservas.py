"""Reservas das áreas comuns: gravação, cancelamento e consultas."""

import secrets
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime

from aurora import banco

RESERVADA = "reservada"
DATA_OCUPADA = "data_ocupada"
CANCELADA = "cancelada"
NAO_ENCONTRADA = "reserva_nao_encontrada"

LIVRE = "livre"
OCUPADA = "ocupada"

_TENTATIVAS_DE_CODIGO = 20


@dataclass(frozen=True)
class Area:
    id: str
    nome: str
    taxa: float


@dataclass(frozen=True)
class Reserva:
    codigo: str
    area: str
    data: str


@dataclass(frozen=True)
class Resultado:
    status: str
    reserva: Reserva | None = None


def _novo_codigo() -> str:
    return f"RSV-{secrets.token_hex(4).upper()}"


def _violou(erro: sqlite3.IntegrityError, *colunas: str) -> bool:
    # why: o SQLite só informa qual restrição única falhou pelo texto do erro.
    campos = ", ".join(f"reservas.{coluna}" for coluna in colunas)
    return str(erro) == f"UNIQUE constraint failed: {campos}"


def reservar(
    apartamento: str, area: str, data: str, *, sessao_id: str, chamada_id: str
) -> Resultado:
    with banco.escrita() as conexao:
        existente = conexao.execute(
            "SELECT codigo, area, data FROM reservas"
            " WHERE sessao_id = ? AND chamada_id = ?",
            (sessao_id, chamada_id),
        ).fetchone()
        if existente:
            return Resultado(RESERVADA, Reserva(**existente))

        for _ in range(_TENTATIVAS_DE_CODIGO):
            codigo = _novo_codigo()
            try:
                conexao.execute(
                    "INSERT INTO reservas"
                    " (codigo, apartamento, area, data, sessao_id, chamada_id)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (codigo, apartamento, area, data, sessao_id, chamada_id),
                )
            except sqlite3.IntegrityError as erro:
                # invariant: quem decide a disputa é o índice único, na própria
                # gravação. Nenhuma consulta prévia de disponibilidade vale.
                if _violou(erro, "area", "data"):
                    return Resultado(DATA_OCUPADA)
                if _violou(erro, "codigo"):
                    continue
                raise
            return Resultado(RESERVADA, Reserva(codigo, area, data))
        raise RuntimeError("não foi possível sortear um código de reserva livre")


def cancelar(apartamento: str, area: str, data: str) -> Resultado:
    # invariant: reserva inexistente e reserva de outro apartamento dão a mesma
    # resposta, para não revelar que a data é de alguém.
    with banco.escrita() as conexao:
        cancelada = conexao.execute(
            "UPDATE reservas SET cancelada_em = ?"
            " WHERE apartamento = ? AND area = ? AND data = ?"
            " AND cancelada_em IS NULL"
            " RETURNING codigo, area, data",
            (datetime.now(UTC).isoformat(), apartamento, area, data),
        ).fetchone()
    if cancelada is None:
        return Resultado(NAO_ENCONTRADA)
    return Resultado(CANCELADA, Reserva(**cancelada))


def listar_areas() -> list[Area]:
    with banco.leitura() as conexao:
        linhas = conexao.execute("SELECT id, nome, taxa FROM areas ORDER BY id")
        return [Area(**linha) for linha in linhas]


def listar_do_apartamento(apartamento: str) -> list[Reserva]:
    with banco.leitura() as conexao:
        linhas = conexao.execute(
            "SELECT codigo, area, data FROM reservas"
            " WHERE apartamento = ? AND cancelada_em IS NULL"
            " ORDER BY data, area",
            (apartamento,),
        )
        return [Reserva(**linha) for linha in linhas]


def disponibilidade(area: str, data: str) -> str:
    with banco.leitura() as conexao:
        ocupada = conexao.execute(
            "SELECT 1 FROM reservas"
            " WHERE area = ? AND data = ? AND cancelada_em IS NULL",
            (area, data),
        ).fetchone()
    return OCUPADA if ocupada else LIVRE
