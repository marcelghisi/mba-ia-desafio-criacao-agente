from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from aurora import banco, reservas

CONCORRENTES = 20


def disputar(pedido):
    """Solta todos os pedidos juntos; exceção em qualquer um falha o teste."""
    largada = Barrier(CONCORRENTES)

    def correr(numero):
        largada.wait(timeout=10)
        return pedido(numero)

    with ThreadPoolExecutor(CONCORRENTES) as executor:
        return list(executor.map(correr, range(CONCORRENTES)))


def ativas(area, data):
    with banco.leitura() as conexao:
        return conexao.execute(
            "SELECT count(*) FROM reservas"
            " WHERE area = ? AND data = ? AND cancelada_em IS NULL",
            (area, data),
        ).fetchone()[0]


def test_disputa_pela_mesma_data_tem_um_vencedor():
    banco.preparar()
    resultados = disputar(
        lambda n: reservas.reservar(
            "101" if n % 2 else "302",
            "salao-de-festas",
            "2031-01-01",
            sessao_id=f"s{n}",
            chamada_id="c1",
        )
    )
    assert Counter(r.status for r in resultados) == {
        "reservada": 1,
        "data_ocupada": CONCORRENTES - 1,
    }
    assert ativas("salao-de-festas", "2031-01-01") == 1


def test_mesma_chamada_em_paralelo_grava_uma_vez():
    banco.preparar()
    resultados = disputar(
        lambda n: reservas.reservar(
            "101", "quadra", "2031-01-01", sessao_id="s1", chamada_id="c1"
        )
    )
    assert len({r.reserva.codigo for r in resultados}) == 1
    assert ativas("quadra", "2031-01-01") == 1
