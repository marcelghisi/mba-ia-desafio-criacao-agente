import pytest

from aurora.tools import comum


@pytest.mark.parametrize("data", ["2030-04-20", "2032-02-29"])
def test_data_valida_volta_igual(data):
    assert comum.validar_data(data) == data


@pytest.mark.parametrize(
    "data",
    [
        "20300420", "2030-02-30", "2031-02-29", "2030-4-2", "20/04/2030", "2030-W16-6",
        "2030-04-20T10:00", " 2030-04-20", "2030-04-20\n", "٢٠٣٠-٠٤-٢٠", "", None, 20300420,
    ],
)
def test_data_invalida_e_recusada(data):
    with pytest.raises(comum.DadosInvalidos):
        comum.validar_data(data)


def test_confirmacao_so_vale_quando_aprovada(contexto):
    assert comum.foi_confirmada(contexto(confirmada=True))
    assert not comum.foi_confirmada(contexto(confirmada=False))
    assert not comum.foi_confirmada(contexto())


def test_formato_dos_resultados():
    assert comum.resultado("ok", x=1) == {"status": "ok", "x": 1}
    recusa = comum.dados_invalidos(comum.DadosInvalidos("motivo do teste"))
    assert recusa == {"status": "dados_invalidos", "motivo": "motivo do teste"}
