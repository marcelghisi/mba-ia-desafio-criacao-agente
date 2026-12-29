"""Banco do domínio: conexões, transações, carga inicial e restauração."""

import json
import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from aurora import config

COMANDO_RESTAURAR = "uv run python -m aurora.restaurar"

_ESQUEMA = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
VERSAO_ESQUEMA = int(re.search(r"PRAGMA user_version = (\d+);", _ESQUEMA)[1])


class VersaoIncompativel(RuntimeError):
    """O arquivo existe, mas foi criado por outra versão do esquema."""


def _abrir() -> sqlite3.Connection:
    caminho = config.caminho_banco()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    conexao = sqlite3.connect(caminho, isolation_level=None)
    try:
        conexao.row_factory = sqlite3.Row
        conexao.execute("PRAGMA busy_timeout = 5000")
        conexao.execute("PRAGMA journal_mode = WAL")
        conexao.execute("PRAGMA foreign_keys = ON")
    except BaseException:
        conexao.close()
        raise
    return conexao


@contextmanager
def _transacao(conexao: sqlite3.Connection) -> Iterator[None]:
    # why: IMMEDIATE pega a trava de escrita já no início; assim quem perde a
    # vez espera pelo busy_timeout em vez de falhar no meio da transação.
    conexao.execute("BEGIN IMMEDIATE")
    try:
        yield
        conexao.execute("COMMIT")
    except BaseException:
        if conexao.in_transaction:
            conexao.execute("ROLLBACK")
        raise


@contextmanager
def leitura() -> Iterator[sqlite3.Connection]:
    with closing(_abrir()) as conexao:
        yield conexao


@contextmanager
def escrita() -> Iterator[sqlite3.Connection]:
    with closing(_abrir()) as conexao, _transacao(conexao):
        yield conexao


def _comandos_do_esquema() -> Iterator[str]:
    comando = ""
    for linha in _ESQUEMA.splitlines(keepends=True):
        comando += linha
        if sqlite3.complete_statement(comando):
            yield comando
            comando = ""


def _ler_dados(nome: str) -> list[dict]:
    caminho = config.DIRETORIO_DADOS / f"{nome}.json"
    return json.loads(caminho.read_text(encoding="utf-8"))


def _criar_e_carregar(conexao: sqlite3.Connection) -> None:
    # hazard: executescript faria COMMIT antes de começar e deixaria o banco
    # pela metade se a carga falhasse. Por isso, um comando por vez.
    for comando in _comandos_do_esquema():
        conexao.execute(comando)
    conexao.executemany(
        "INSERT INTO apartamentos (numero) VALUES (:numero)",
        [{"numero": a["numero"]} for a in _ler_dados("apartamentos")],
    )
    conexao.executemany(
        "INSERT INTO areas (id, nome, taxa) VALUES (:id, :nome, :taxa)",
        _ler_dados("areas"),
    )
    conexao.executemany(
        "INSERT INTO reservas (codigo, apartamento, area, data)"
        " VALUES (:codigo, :apartamento, :area, :data)",
        _ler_dados("reservas"),
    )
    conexao.executemany(
        "INSERT INTO visitantes (apartamento, nome, data)"
        " VALUES (:apartamento, :nome, :data)",
        _ler_dados("visitantes"),
    )
    if conexao.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("dados/ cita apartamento ou área que não existe")


def _tabelas(conexao: sqlite3.Connection) -> list[str]:
    return [
        linha["name"]
        for linha in conexao.execute(
            "SELECT name FROM sqlite_master"
            " WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        )
    ]


def preparar() -> None:
    """Cria e carrega um banco novo; recusa um de outra versão."""
    with escrita() as conexao:
        versao = conexao.execute("PRAGMA user_version").fetchone()[0]
        if versao == 0 and not _tabelas(conexao):
            _criar_e_carregar(conexao)
        elif versao != VERSAO_ESQUEMA:
            raise VersaoIncompativel(
                f"O banco está na versão {versao} do esquema, e a API espera a"
                f" {VERSAO_ESQUEMA}. Restaure os dados com: {COMANDO_RESTAURAR}"
            )


def restaurar() -> None:
    """Devolve o domínio ao estado de dados/, sem tocar nas sessões."""
    with closing(_abrir()) as conexao:
        # why: a ordem das tabelas de um esquema antigo é desconhecida. O
        # foreign_key_check da carga refaz a conferência antes do COMMIT.
        conexao.execute("PRAGMA foreign_keys = OFF")
        with _transacao(conexao):
            for tabela in _tabelas(conexao):
                conexao.execute(f'DROP TABLE "{tabela}"')
            _criar_e_carregar(conexao)
