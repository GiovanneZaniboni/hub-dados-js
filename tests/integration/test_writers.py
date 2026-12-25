import datetime as dt
import json
import sqlite3

import openpyxl
import pytest

from hub_dados import HubError, unificar
from hub_dados.readers import ler_arquivo
from hub_dados.writers import gravar
from hub_dados.writers.text_formats import csv_seguro


@pytest.fixture
def resultado(arquivo, esquema):
    e = esquema(
        "Código",
        {"nome": "Valor", "tipo": "decimal"},
        {"nome": "Data", "tipo": "data"},
        {"nome": "Ok", "tipo": "booleano"},
        coluna_origem=None,
    )
    texto = (
        "codigo;valor;data;ok;extra;=perigo\n"
        "007;1.234,50;31/01/2024;sim;1;=1+1\n"
        "008;abc;;;2;#N/A\n"
        "009;12345678901234567,5;01/01/1800;não;3;O'B\"x\n"
    )
    return unificar([arquivo("a.csv", texto)], e)


def test_xlsx_tipos_reais_e_nunca_formula(resultado, tmp_path):
    aba = openpyxl.load_workbook(gravar(resultado, tmp_path / "s.xlsx")).active
    linhas = [[c.value for c in li] for li in aba.iter_rows()]
    assert linhas[1] == ["007", 1234.5, dt.datetime(2024, 1, 31), True, 1, "=1+1"]
    assert linhas[2] == ["008", "abc", None, None, 2, "#N/A"]
    # Precisão e datas fora do alcance do Excel seguem como texto.
    assert linhas[3][1:4] == ["12345678901234567.5", "1800-01-01", False]
    assert {c.data_type for li in aba.iter_rows() for c in li} <= {"s", "n", "d", "b"}
    assert aba["C2"].number_format == "dd/mm/yyyy"


def test_xlsx_ida_e_volta(resultado, tmp_path):
    volta = ler_arquivo(gravar(resultado, tmp_path / "s.xlsx")).dados
    assert volta.values.tolist() == resultado.dados.values.tolist()


def test_csv_seguro():
    casos = {"=1+1": "'=1+1", "@cmd": "'@cmd", "+55 11": "'+55 11", "-5": "-5", "-5,5": "-5,5", "ok": "ok", "": ""}
    assert {v: csv_seguro(v) for v in casos} == casos


def test_csv(resultado, tmp_path):
    texto = gravar(resultado, tmp_path / "s.csv").read_bytes().decode("utf-8")
    assert texto.startswith('\ufeff"Código";"Valor";"Data";"Ok";"extra";"\'=perigo"\r\n')
    assert '"007";"1234.5";"2024-01-31";"TRUE";"1";"\'=1+1"\r\n' in texto


def test_json(resultado, tmp_path):
    dados = json.loads(gravar(resultado, tmp_path / "s.json").read_text("utf-8"))
    assert [d["Código"] for d in dados] == ["007", "008", "009"]
    assert dados[2]["=perigo"] == "O'B\"x"


def test_sql_roda_no_sqlite_com_nomes_e_valores_maliciosos(arquivo, esquema, tmp_path):
    linhas = "".join(f'{i};"x\'); DROP TABLE dados_unificados;--"\n' for i in range(1200))
    r = unificar([arquivo("a.csv", 'id;"a""b); --"\n' + linhas)], esquema("id"))
    banco = sqlite3.connect(":memory:")
    banco.executescript(gravar(r, tmp_path / "s.sql").read_text("utf-8"))
    assert banco.execute('SELECT count(*), max("a""b); --") FROM dados_unificados').fetchone() == (
        1200,
        "x'); DROP TABLE dados_unificados;--",
    )


def test_formato_invalido_e_falha_nao_deixa_restos(resultado, tmp_path, monkeypatch):
    pasta = tmp_path / "saida"
    with pytest.raises(HubError):
        gravar(resultado, pasta / "s.pdf")
    destino = gravar(resultado, pasta / "s.csv")
    antes = destino.read_bytes()

    def falhar(*_):
        raise OSError("disco cheio")

    monkeypatch.setitem(__import__("hub_dados.writers", fromlist=["x"]).ESCRITORES, ".csv", falhar)
    with pytest.raises(HubError, match="disco cheio"):
        gravar(resultado, destino)
    assert destino.read_bytes() == antes
    assert list(pasta.iterdir()) == [destino]
