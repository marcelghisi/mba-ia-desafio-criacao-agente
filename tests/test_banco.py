import sqlite3

import pytest

from aurora import banco, config


@pytest.fixture(autouse=True)
def banco_pronto(diretorio_var):
    banco.preparar()


def inserir_reserva(codigo, data="2031-01-01", cancelada_em=None, sessao=None, chamada=None):
    with banco.escrita() as conexao:
        conexao.execute(
            "INSERT INTO reservas VALUES (?, '101', 'quadra', ?, ?, ?, ?)",
            (codigo, data, cancelada_em, sessao, chamada),
        )


def inserir_visitante(nome="Visita Teste", data="2031-01-01", sessao=None, chamada=None):
    with banco.escrita() as conexao:
        conexao.execute(
            "INSERT INTO visitantes (apartamento, nome, data, sessao_id, chamada_id)"
            " VALUES ('101', ?, ?, ?, ?)",
            (nome, data, sessao, chamada),
        )


def test_uma_reserva_ativa_por_area_e_data():
    inserir_reserva("A")
    with pytest.raises(sqlite3.IntegrityError, match="reservas.area, reservas.data"):
        inserir_reserva("B")


def test_reserva_cancelada_libera_a_data_mas_nao_o_codigo():
    inserir_reserva("A", cancelada_em="2030-12-01T00:00:00+00:00")
    inserir_reserva("B")
    with pytest.raises(sqlite3.IntegrityError, match="reservas.codigo"):
        inserir_reserva("A", data="2031-01-02")


def test_chamada_e_unica_dentro_da_sessao():
    inserir_reserva("A", sessao="s1", chamada="c1")
    inserir_reserva("B", data="2031-01-02", sessao="s2", chamada="c1")
    with pytest.raises(sqlite3.IntegrityError, match="reservas.sessao_id"):
        inserir_reserva("C", data="2031-01-03", sessao="s1", chamada="c1")

    inserir_visitante(sessao="s1", chamada="c1")
    inserir_visitante(sessao="s2", chamada="c1")
    with pytest.raises(sqlite3.IntegrityError, match="visitantes.sessao_id"):
        inserir_visitante(sessao="s1", chamada="c1")


@pytest.mark.parametrize("data", ["20310101", "2031-02-30", "2031-1-1", "amanhã", ""])
def test_data_fora_do_formato_e_recusada(data):
    with pytest.raises(sqlite3.IntegrityError):
        inserir_reserva("A", data=data)
    with pytest.raises(sqlite3.IntegrityError):
        inserir_visitante(data=data)


def test_sessao_e_chamada_andam_juntas():
    with pytest.raises(sqlite3.IntegrityError):
        inserir_reserva("A", sessao="s1")
    with pytest.raises(sqlite3.IntegrityError):
        inserir_visitante(chamada="c1")


def test_nome_vazio_e_apartamento_desconhecido_sao_recusados():
    with pytest.raises(sqlite3.IntegrityError):
        inserir_visitante(nome="   ")
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        with banco.escrita() as conexao:
            conexao.execute(
                "INSERT INTO visitantes (apartamento, nome, data)"
                " VALUES ('999', 'Visita Teste', '2031-01-01')"
            )


def test_erro_desfaz_a_transacao_inteira():
    with pytest.raises(RuntimeError):
        with banco.escrita() as conexao:
            conexao.execute("DELETE FROM reservas")
            raise RuntimeError
    with banco.leitura() as conexao:
        assert conexao.execute("SELECT count(*) FROM reservas").fetchone()[0] == 3


def test_banco_fica_em_wal():
    with sqlite3.connect(config.caminho_banco()) as conexao:
        assert conexao.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    conexao.close()
