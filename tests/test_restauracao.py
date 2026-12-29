import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys

import pytest

from aurora import banco, config


def dominio():
    with banco.leitura() as conexao:
        reservas = conexao.execute(
            "SELECT codigo, apartamento, area, data FROM reservas"
            " WHERE cancelada_em IS NULL ORDER BY codigo"
        ).fetchall()
        visitantes = conexao.execute(
            "SELECT apartamento, nome, data FROM visitantes ORDER BY nome"
        ).fetchall()
    return [dict(r) for r in reservas], [dict(v) for v in visitantes]


def dados_iniciais():
    def ler(nome):
        return json.loads((config.DIRETORIO_DADOS / nome).read_text(encoding="utf-8"))

    return (
        sorted(ler("reservas.json"), key=lambda r: r["codigo"]),
        sorted(ler("visitantes.json"), key=lambda v: v["nome"]),
    )


def mudar_tudo():
    with banco.escrita() as conexao:
        conexao.execute("UPDATE reservas SET cancelada_em = '2030-01-01T00:00:00+00:00'")
        conexao.execute(
            "INSERT INTO reservas (codigo, apartamento, area, data)"
            " VALUES ('NOVA', '101', 'quadra', '2031-01-01')"
        )
        conexao.execute(
            "INSERT INTO visitantes (apartamento, nome, data)"
            " VALUES ('101', 'Visita Teste', '2031-01-01')"
        )


def rodar_comando():
    return subprocess.run(
        [sys.executable, "-m", "aurora.restaurar"],
        cwd=config.RAIZ,
        capture_output=True,
        text=True,
    )


def test_comando_cria_o_banco_quando_nao_existe(diretorio_var):
    assert not diretorio_var.exists()
    resultado = rodar_comando()
    assert resultado.returncode == 0, resultado.stderr
    assert dominio() == dados_iniciais()
    reservas, visitantes = dominio()
    assert (len(reservas), len(visitantes)) == (3, 2)


def test_preparar_carrega_banco_novo_e_preserva_o_existente():
    banco.preparar()
    assert dominio() == dados_iniciais()
    mudar_tudo()
    depois = dominio()
    banco.preparar()
    assert dominio() == depois


def test_restaurar_desfaz_criacoes_e_cancelamentos():
    banco.preparar()
    mudar_tudo()
    assert dominio() != dados_iniciais()
    banco.restaurar()
    assert dominio() == dados_iniciais()


def test_falha_no_meio_da_carga_mantem_os_dados_anteriores(tmp_path, monkeypatch):
    banco.preparar()
    mudar_tudo()
    antes = dominio()

    copia = tmp_path / "dados"
    shutil.copytree(config.DIRETORIO_DADOS, copia)
    visitantes = json.loads((copia / "visitantes.json").read_text(encoding="utf-8"))
    visitantes[-1]["data"] = "2030-02-30"
    (copia / "visitantes.json").write_text(json.dumps(visitantes), encoding="utf-8")
    monkeypatch.setattr(config, "DIRETORIO_DADOS", copia)

    with pytest.raises(sqlite3.IntegrityError):
        banco.restaurar()
    assert dominio() == antes


def test_carga_recusa_referencia_inexistente(tmp_path, monkeypatch):
    banco.preparar()
    antes = dominio()
    copia = tmp_path / "dados"
    shutil.copytree(config.DIRETORIO_DADOS, copia)
    (copia / "areas.json").write_text("[]", encoding="utf-8")
    monkeypatch.setattr(config, "DIRETORIO_DADOS", copia)

    with pytest.raises(ValueError):
        banco.restaurar()
    assert dominio() == antes


@pytest.mark.parametrize("versao", [0, banco.VERSAO_ESQUEMA + 1])
def test_versao_diferente_impede_a_subida_e_a_restauracao_resolve(versao):
    banco.preparar()
    with banco.leitura() as conexao:
        conexao.execute("CREATE TABLE antiga (x REFERENCES reservas (codigo))")
        conexao.execute("INSERT INTO antiga SELECT codigo FROM reservas")
        conexao.execute(f"PRAGMA user_version = {versao}")

    with pytest.raises(banco.VersaoIncompativel, match="aurora.restaurar"):
        banco.preparar()

    banco.restaurar()
    banco.preparar()
    assert dominio() == dados_iniciais()


def test_restaurar_nao_toca_nas_sessoes_nem_em_dados(diretorio_var):
    banco.preparar()
    sessoes = config.caminho_sessoes()
    with sqlite3.connect(sessoes) as conexao:
        conexao.execute("CREATE TABLE sessions (id TEXT)")
    conexao.close()

    def resumo():
        arquivos = [sessoes, *sorted(config.DIRETORIO_DADOS.iterdir())]
        return [hashlib.sha256(a.read_bytes()).hexdigest() for a in arquivos]

    antes = resumo()
    banco.restaurar()
    assert resumo() == antes


def test_restaurar_com_outra_conexao_aberta():
    banco.preparar()
    mudar_tudo()
    with banco.leitura() as aberta:
        assert aberta.execute("SELECT count(*) FROM reservas").fetchone()[0] == 4
        resultado = rodar_comando()
        assert resultado.returncode == 0, resultado.stderr
        assert aberta.execute("SELECT count(*) FROM reservas").fetchone()[0] == 3
