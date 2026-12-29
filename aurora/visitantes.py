"""Autorizações de visitantes: gravação e consulta."""

from dataclasses import dataclass

from aurora import banco


@dataclass(frozen=True)
class Visitante:
    nome: str
    data: str


def autorizar(
    apartamento: str, nome: str, data: str, *, sessao_id: str, chamada_id: str
) -> Visitante:
    nome = nome.strip()
    if not nome:
        raise ValueError("o nome do visitante está vazio")
    with banco.escrita() as conexao:
        # invariant: a mesma chamada de tool, executada de novo, devolve a
        # autorização existente em vez de gravar outra.
        existente = conexao.execute(
            "SELECT nome, data FROM visitantes"
            " WHERE sessao_id = ? AND chamada_id = ?",
            (sessao_id, chamada_id),
        ).fetchone()
        if existente:
            return Visitante(**existente)
        conexao.execute(
            "INSERT INTO visitantes (apartamento, nome, data, sessao_id, chamada_id)"
            " VALUES (?, ?, ?, ?, ?)",
            (apartamento, nome, data, sessao_id, chamada_id),
        )
    return Visitante(nome, data)


def listar_do_apartamento(apartamento: str) -> list[Visitante]:
    with banco.leitura() as conexao:
        linhas = conexao.execute(
            "SELECT nome, data FROM visitantes"
            " WHERE apartamento = ? ORDER BY data, nome",
            (apartamento,),
        )
        return [Visitante(**linha) for linha in linhas]
