import pytest

from aurora import banco, visitantes
from aurora.visitantes import Visitante


@pytest.fixture(autouse=True)
def banco_pronto(diretorio_var):
    banco.preparar()


def autorizar(apartamento="101", nome="Visita Teste", data="2031-01-01", sessao="s1", chamada="c1"):
    return visitantes.autorizar(
        apartamento, nome, data, sessao_id=sessao, chamada_id=chamada
    )


def total_gravado():
    with banco.leitura() as conexao:
        return conexao.execute("SELECT count(*) FROM visitantes").fetchone()[0]


def test_autorizacao_aparece_so_no_proprio_apartamento():
    visitante = autorizar()
    assert visitante == Visitante("Visita Teste", "2031-01-01")
    assert visitante in visitantes.listar_do_apartamento("101")
    assert visitante not in visitantes.listar_do_apartamento("302")


def test_mesma_chamada_mantem_uma_autorizacao():
    antes = total_gravado()
    assert autorizar() == autorizar()
    assert total_gravado() == antes + 1


def test_mesma_chamada_em_outra_sessao_e_pedido_novo():
    antes = total_gravado()
    autorizar(sessao="s1")
    outro = autorizar(apartamento="302", nome="Outra Visita", sessao="s2")
    assert outro.nome == "Outra Visita"
    assert total_gravado() == antes + 2


@pytest.mark.parametrize("nome", ["", "   ", "\t\n"])
def test_nome_vazio_e_recusado_sem_gravar(nome):
    antes = total_gravado()
    with pytest.raises(ValueError):
        autorizar(nome=nome)
    assert total_gravado() == antes


def test_espacos_das_pontas_sao_removidos():
    assert autorizar(nome="  Visita Teste ").nome == "Visita Teste"


def test_lista_ordenada_por_data_e_nome():
    autorizar(nome="Visita C", data="2032-01-02", chamada="c1")
    autorizar(nome="Visita B", data="2032-01-01", chamada="c2")
    autorizar(nome="Visita A", data="2032-01-02", chamada="c3")
    novos = [v for v in visitantes.listar_do_apartamento("101") if v.data >= "2032"]
    assert [v.nome for v in novos] == ["Visita B", "Visita A", "Visita C"]


def test_apartamento_sem_visitantes_tem_lista_vazia():
    assert visitantes.listar_do_apartamento("999") == []
