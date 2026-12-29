import pytest

from aurora import config, regulamento
from aurora.tools.regulamento import ler_capitulo


def test_quatorze_capitulos_cobrem_o_arquivo_inteiro():
    capitulos = regulamento.capitulos()
    assert [c.numero for c in capitulos] == list(range(1, 15))
    arquivo = (config.DIRETORIO_DADOS / "regulamento.md").read_text(encoding="utf-8")
    cabecalho = arquivo[: arquivo.index("## Capítulo")]
    juntos = cabecalho + "\n".join(c.texto for c in capitulos)
    assert juntos.split() == arquivo.split()
    assert all(c.texto.count("## Capítulo") == 1 for c in capitulos)


def test_indice_traz_numeros_e_titulos_sem_os_artigos():
    linhas = regulamento.indice().splitlines()
    assert len(linhas) == 14
    assert linhas[3] == "4. Piscina"
    assert "Art." not in regulamento.indice()
    # why: o ADK trata chaves na instrução como variáveis do estado da sessão.
    assert not set("{}") & set(regulamento.indice())


def test_ler_capitulo_devolve_so_o_capitulo_pedido():
    lido = ler_capitulo(4)
    assert lido["status"] == "ok"
    assert lido["texto"] == regulamento.capitulo(4).texto
    assert "Aos domingos e feriados, a piscina funciona das 9h às 20h" in lido["texto"]


@pytest.mark.parametrize("numero", [0, 15, -1, "4", "IV", None, 4.5])
def test_numero_invalido_e_recusado(numero):
    lido = ler_capitulo(numero)
    assert lido["status"] == "dados_invalidos"
    assert "1 a 14" in lido["motivo"]
    assert "texto" not in lido
