import re
import sqlite3

import pytest

from aurora import banco, reservas


@pytest.fixture(autouse=True)
def banco_pronto(diretorio_var):
    banco.preparar()


def reservar(apartamento="101", area="quadra", data="2031-01-01", sessao="s1", chamada="c1"):
    return reservas.reservar(
        apartamento, area, data, sessao_id=sessao, chamada_id=chamada
    )


def total_gravado():
    with banco.leitura() as conexao:
        return conexao.execute("SELECT count(*) FROM reservas").fetchone()[0]


def sortear(monkeypatch, *codigos):
    sorteio = iter(codigos)
    monkeypatch.setattr(reservas, "_novo_codigo", lambda: next(sorteio))


def test_reserva_gravada_aparece_so_no_proprio_apartamento():
    resultado = reservar()
    assert resultado.status == "reservada"
    assert re.fullmatch(r"RSV-[0-9A-F]{8}", resultado.reserva.codigo)
    assert (resultado.reserva.area, resultado.reserva.data) == ("quadra", "2031-01-01")
    assert resultado.reserva in reservas.listar_do_apartamento("101")
    assert resultado.reserva not in reservas.listar_do_apartamento("302")


def test_data_ocupada_e_recusada_sem_dizer_de_quem_e():
    antes = total_gravado()
    resultado = reservar(area="salao-de-festas", data="2030-03-16")
    assert resultado == reservas.Resultado("data_ocupada")
    assert total_gravado() == antes


def test_data_cancelada_volta_a_aceitar_reserva_com_outro_codigo():
    primeira = reservar(chamada="c1").reserva
    assert reservas.cancelar("101", "quadra", "2031-01-01").status == "cancelada"
    segunda = reservar(apartamento="302", chamada="c2")
    assert segunda.status == "reservada"
    assert segunda.reserva.codigo != primeira.codigo


def test_codigo_ja_usado_e_sorteado_de_novo(monkeypatch):
    # RSV-1377 está ativo; depois do cancelamento, continua reservado ao histórico.
    sortear(monkeypatch, "RSV-1377", "RSV-NOVO1")
    assert reservar(chamada="c1").reserva.codigo == "RSV-NOVO1"

    assert reservas.cancelar("101", "quadra", "2030-03-09").status == "cancelada"
    sortear(monkeypatch, "RSV-1377", "RSV-NOVO2")
    resultado = reservar(data="2030-03-09", chamada="c2")
    assert resultado.reserva.codigo == "RSV-NOVO2"


def test_codigo_repetido_nao_esconde_data_ocupada(monkeypatch):
    sortear(monkeypatch, "RSV-1377", "RSV-NOVO1")
    resultado = reservar(area="salao-de-festas", data="2030-03-16")
    assert resultado.status == "data_ocupada"


def test_mesma_chamada_devolve_a_reserva_existente():
    primeira = reservar()
    depois_da_primeira = total_gravado()
    assert reservar() == primeira
    assert total_gravado() == depois_da_primeira


def test_mesma_chamada_em_outra_sessao_e_pedido_novo():
    primeira = reservar(sessao="s1")
    segunda = reservar(apartamento="302", data="2031-01-02", sessao="s2")
    assert segunda.status == "reservada"
    assert segunda.reserva.codigo != primeira.reserva.codigo
    assert segunda.reserva.data == "2031-01-02"


def test_cancelar_reserva_alheia_e_igual_a_inexistente():
    alheia = reservas.cancelar("101", "salao-de-festas", "2030-03-16")
    inexistente = reservas.cancelar("101", "salao-de-festas", "2031-05-05")
    assert alheia == inexistente == reservas.Resultado("reserva_nao_encontrada")
    assert reservas.disponibilidade("salao-de-festas", "2030-03-16") == "ocupada"
    assert [r.codigo for r in reservas.listar_do_apartamento("302")] == ["RSV-4821"]


def test_cancelar_duas_vezes_so_vale_na_primeira():
    assert reservas.cancelar("101", "quadra", "2030-03-09").status == "cancelada"
    assert reservas.cancelar("101", "quadra", "2030-03-09").status == "reserva_nao_encontrada"
    assert reservas.listar_do_apartamento("101") == []


def test_disponibilidade_acompanha_reserva_e_cancelamento():
    assert reservas.disponibilidade("quadra", "2031-01-01") == "livre"
    reservar()
    assert reservas.disponibilidade("quadra", "2031-01-01") == "ocupada"
    assert reservas.disponibilidade("churrasqueira", "2031-01-01") == "livre"
    reservas.cancelar("101", "quadra", "2031-01-01")
    assert reservas.disponibilidade("quadra", "2031-01-01") == "livre"


def test_listar_areas_traz_a_taxa():
    taxas = {area.id: area.taxa for area in reservas.listar_areas()}
    assert taxas == {"salao-de-festas": 150.0, "churrasqueira": 80.0, "quadra": 0}


def test_violacao_que_nao_e_de_disputa_nao_vira_recusa():
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        reservar(area="piscina")
