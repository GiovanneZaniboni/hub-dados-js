import json

import pytest

from hub_dados.cli import ERRO, OK, PARCIAL, main

ESQUEMA = (
    "nome: t\ncolunas:\n  - {nome: Nome, obrigatoria: true, sinonimos: [cliente]}\n  - {nome: Valor, tipo: decimal}\n"
)


@pytest.fixture
def pasta(tmp_path):
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    (entrada / "a.csv").write_text("cliente;valor\nSegredo;1,5\n", "utf-8")
    (entrada / "~$a.xlsx").write_text("temporário do Excel")
    (entrada / "leia.md").write_text("ignorado")
    (tmp_path / "e.yaml").write_text(ESQUEMA, "utf-8")
    return tmp_path


def unificar(pasta, *extra, saida="saida/r.csv"):
    return main(["unificar", str(pasta / "entrada"), "-e", str(pasta / "e.yaml"), "-s", str(pasta / saida), *extra])


def test_unificar_grava_resultado_e_relatorio_sem_expor_dados(pasta, capsys):
    assert unificar(pasta) == OK
    assert "Segredo" in (pasta / "saida/r.csv").read_text("utf-8-sig")
    relatorio = (pasta / "saida/r.relatorio.json").read_text("utf-8")
    assert json.loads(relatorio)["linhas"] == 1
    assert "Segredo" not in relatorio + capsys.readouterr().err


def test_nao_sobrescreve_sem_pedir(pasta):
    assert unificar(pasta) == OK
    assert unificar(pasta) == ERRO
    assert unificar(pasta, "--sobrescrever") == OK


def test_saida_na_pasta_de_entrada_e_formato_invalido(pasta):
    assert unificar(pasta, saida="entrada/r.csv") == ERRO
    assert unificar(pasta, saida="saida/r.pdf") == ERRO


def test_arquivo_rejeitado_exige_parcial(pasta):
    (pasta / "entrada/ruim.csv").write_text("x\n1\n")
    assert unificar(pasta) == ERRO
    assert not (pasta / "saida").exists()
    assert unificar(pasta, "--parcial") == PARCIAL
    (pasta / "entrada/a.csv").unlink()
    assert unificar(pasta, "--parcial", "--sobrescrever") == ERRO


def test_inspecionar_e_validar(pasta, capsys):
    esquema = str(pasta / "e.yaml")
    assert main(["inspecionar", str(pasta / "entrada"), "-e", esquema]) == OK
    assert "cliente -> Nome [sinonimo]" in capsys.readouterr().out
    assert main(["validar-esquema", esquema]) == OK
    assert main(["validar-esquema", "nao-existe"]) == ERRO
    assert main(["inspecionar", str(pasta / "nada"), "-e", esquema]) == ERRO


def test_gerar_esquema_produz_yaml_valido_sem_dados(pasta):
    novo = pasta / "novo.yaml"
    assert main(["gerar-esquema", str(pasta / "entrada"), "-s", str(novo)]) == OK
    assert "cliente" in novo.read_text("utf-8")
    assert "Segredo" not in novo.read_text("utf-8")
    assert main(["validar-esquema", str(novo)]) == OK
    assert main(["gerar-esquema", str(pasta / "entrada"), "-s", str(novo)]) == ERRO
