import contextlib
import datetime as dt
import io
from dataclasses import replace

import openpyxl
import pytest
import xlwt

from hub_dados.errors import HubError, LeituraError, LimiteError
from hub_dados.limits import LIMITES
from hub_dados.readers import OpcoesLeitura, ler_arquivo
from hub_dados.readers.csv_reader import detectar_delimitador
from hub_dados.readers.table import celula_para_texto


def linhas(tabela):
    return tabela.dados.values.tolist()


def txt(ref, valor):
    return f'<c r="{ref}" t="inlineStr"><is><t>{valor}</t></is></c>'


# ---- CSV ----------------------------------------------------------------------


def test_csv_do_excel_brasileiro(arquivo):
    t = ler_arquivo(arquivo("a.csv", '\ufeffNome;Obs;Valor\r\n"Ação ""X""";"l1\nl2";"1.234,50"\r\nJosé;;10\r\n'))
    assert list(t.dados.columns) == ["Nome", "Obs", "Valor"]
    assert linhas(t) == [['Ação "X"', "l1\nl2", "1.234,50"], ["José", "", "10"]]
    assert list(t.dados.index) == [2, 4]  # linhas físicas, mesmo com quebra dentro da célula


def test_csv_windows_1252_tsv_e_linha_unica_cr(arquivo):
    assert list(ler_arquivo(arquivo("a.csv", "Descrição;Preço\nA;1\n".encode("cp1252"))).dados.columns) == [
        "Descrição",
        "Preço",
    ]
    assert linhas(ler_arquivo(arquivo("a.tsv", "x\ty\n1\t2"))) == [["1", "2"]]
    assert linhas(ler_arquivo(arquivo("b.csv", "x;y\r1;2\r"))) == [["1", "2"]]


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [("a;b;c\n1;2;3", ";"), ("a,b\n1,2", ","), ("a\tb\n1\t2", "\t"), ('"a;b",c\n"1;2",3', ","), ("nada", ",")],
)
def test_delimitador(texto, esperado):
    assert detectar_delimitador(texto) == esperado


def test_csv_cabecalhos_ruins_linhas_curtas_e_longas(arquivo):
    t = ler_arquivo(arquivo("a.csv", "\nNome;Nome;\nA;B;C\nD\n\n1;2;3;4\n"))
    assert list(t.dados.columns) == ["Nome", "Nome (2)", "Coluna_3", "Coluna_4"]
    assert linhas(t) == [["A", "B", "C", ""], ["D", "", "", ""], ["1", "2", "3", "4"]]
    assert len(t.avisos) == 1


@pytest.mark.parametrize("texto", ['a,b\n"x,1', 'a,b\n1,2\n"abc\nd,e\nf,g\n'])
def test_csv_aspas_nao_fechadas_e_erro(arquivo, texto):
    with pytest.raises(LeituraError, match="aspas"):
        ler_arquivo(arquivo("a.csv", texto))


def test_limites_de_csv(arquivo):
    c = arquivo("a.csv", "a,b,c\n1,2,3\n4,5,6\n")
    for limite in ({"max_linhas_arquivo": 1}, {"max_colunas": 2}, {"max_bytes_arquivo": 3}):
        with pytest.raises(LimiteError):
            ler_arquivo(c, limites=replace(LIMITES, **limite))
    with pytest.raises(LimiteError):
        ler_arquivo(arquivo("b.csv", "a\nbbbbbbbbbb"), limites=replace(LIMITES, max_chars_celula=5))


# ---- detecção -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("nome", "conteudo", "trecho"),
    [
        ("a.xlsb", b"x", "xlsb"),
        ("a.exe", b"x", "não suportado"),
        ("semext", b"x", "não suportado"),
        ("a.csv", b"A\x00B", "texto"),
        ("a.csv", b"%PDF-1.7", "texto"),
        ("a.csv", b"PK\x03\x04", "texto"),
        ("a.csv", b"\n\n", "vazio"),
        ("a.xls", b"<html><table>", "HTML"),
        ("a.xlsx", b"PK\x03\x04lixo", "válido"),
        ("a.xls", bytes.fromhex("d0cf11e0a1b11ae1") + b"lixo" * 200, "corrompido"),
    ],
)
def test_arquivos_recusados(arquivo, nome, conteudo, trecho):
    with pytest.raises(LeituraError, match=trecho):
        ler_arquivo(arquivo(nome, conteudo))


def test_texto_com_extensao_de_excel_e_lido_com_aviso(arquivo):
    t = ler_arquivo(arquivo("a.xls", "a;b\n1;2\n"))
    assert linhas(t) == [["1", "2"]]
    assert "CSV" in t.avisos[0]


# ---- XLSX -----------------------------------------------------------------------


def test_celula_para_texto():
    assert celula_para_texto(0.30000000000000004) == "0.3"
    assert celula_para_texto(5.0) == "5"
    assert celula_para_texto(1e20) == "100000000000000000000"
    assert celula_para_texto(1e-7) == "0.0000001"
    assert celula_para_texto(True) == "TRUE"
    assert celula_para_texto(dt.datetime(2024, 1, 1)) == "2024-01-01"
    assert celula_para_texto(dt.datetime(2024, 1, 1, 11, 59, 59, 999_999)) == "2024-01-01 12:00"
    assert celula_para_texto(dt.timedelta(hours=36, seconds=5)) == "36:00:05"


def test_xlsx_tipos_filtro_mescla_erro_abas(tmp_path):
    livro = openpyxl.Workbook()
    aba = livro.active
    aba.title = "Vendas"
    livro.create_sheet("Pequena")["A1"] = "x"
    aba.append(["Relatório"])
    aba.append([])
    aba.append(["Região", "Código", "Data", "Valor", "Ok"])
    aba.append(["Sul", "007", dt.date(2024, 1, 31), 10.5, True])
    aba.append([None, "008", dt.datetime(2024, 1, 31, 8, 30), 20, False])
    aba.append(["Norte", "009", None, "#N/A", None])
    aba.merge_cells("A4:A5")
    aba.row_dimensions[6].hidden = True
    livro.save(tmp_path / "v.xlsx")

    t = ler_arquivo(tmp_path / "v.xlsx")
    assert t.aba == "Vendas"
    assert list(t.dados.columns) == ["Região", "Código", "Data", "Valor", "Ok"]
    assert linhas(t) == [
        ["Sul", "007", "2024-01-31", "10.5", "TRUE"],
        ["Sul", "008", "2024-01-31 08:30", "20", "FALSE"],
        ["Norte", "009", "", "#N/A", ""],
    ]
    assert t.ocultas == {6}
    assert len(t.avisos) == 2

    outra = ler_arquivo(tmp_path / "v.xlsx", OpcoesLeitura(aba="Pequena"))
    assert list(outra.dados.columns) == ["x"]
    with pytest.raises(LeituraError, match="Sumiu"):
        ler_arquivo(tmp_path / "v.xlsx", OpcoesLeitura(aba="Sumiu"))
    com_linha = ler_arquivo(tmp_path / "v.xlsx", OpcoesLeitura(linha_cabecalho=4))
    assert com_linha.dados.columns[0] == "Sul"


def test_xlsx_formula_sem_valor_e_celulas_esparsas(xlsx_manual):
    t = ler_arquivo(
        xlsx_manual(
            f'<row r="2">{txt("B2", "a")}{txt("D2", "d")}</row>'
            '<row r="4"><c r="B4"><f>1+1</f></c><c r="D4"><f>2+2</f><v>4</v></c></row>'
        )
    )
    assert list(t.dados.columns) == ["Coluna_1", "a", "Coluna_3", "d"]
    assert linhas(t) == [["", "", "", "4"]]
    assert list(t.dados.index) == [4]
    assert "1 fórmula(s)" in t.avisos[0]


def test_xlsx_mescla_de_coluna_inteira_nao_cria_linhas(xlsx_manual):
    t = ler_arquivo(
        xlsx_manual(
            f'<row r="1">{txt("A1", "a")}{txt("B1", "b")}</row><row r="2">{txt("A2", "x")}{txt("B2", "1")}</row>'
            f'<row r="3">{txt("B3", "2")}</row>',
            depois='<mergeCells><mergeCell ref="A2:A1048576"/></mergeCells>',
        )
    )
    assert linhas(t) == [["x", "1"], ["x", "2"]]


def test_xlsx_hostil(xlsx_manual):
    bom = f'<row r="1">{txt("A1", "a")}</row>'
    dtd = '<!DOCTYPE x [<!ENTITY a "aaaa">]><sst><si><t>&a;</t></si></sst>'
    with pytest.raises(LeituraError, match="DTD"):
        ler_arquivo(xlsx_manual(bom, extras={"xl/sharedStrings.xml": dtd}))
    with pytest.raises(LeituraError):
        ler_arquivo(xlsx_manual('<row r="1"><c r="A1"><v>1</v></row>'))
    with pytest.raises(LeituraError, match="vazia"):
        ler_arquivo(xlsx_manual(""))
    for linha in ('<row r="1"><c r="ZZ1"><v>1</v></c></row>', '<row r="9999999"><c r="A9999999"><v>1</v></c></row>'):
        with pytest.raises(LimiteError):
            ler_arquivo(xlsx_manual(linha))
    esparso = bom + '<row r="1048576"><c r="IV1048576"><v>1</v></c></row>'
    with pytest.raises(LimiteError, match="área"):
        ler_arquivo(xlsx_manual(esparso))
    normal = xlsx_manual(bom)
    for limite in ({"max_bytes_descompactados": 100}, {"max_entradas_zip": 2}):
        with pytest.raises(LimiteError):
            ler_arquivo(normal, limites=replace(LIMITES, **limite))


def test_xlsx_truncado_ou_alterado_sempre_da_erro_previsto(xlsx_manual, arquivo):
    original = xlsx_manual(f'<row r="1">{txt("A1", "a")}</row><row r="2">{txt("A2", "b")}</row>').read_bytes()
    assert linhas(ler_arquivo(arquivo("bom.xlsx", original))) == [["b"]]
    for i in range(0, len(original), 3):
        for ruim in (original[:i], original[:i] + bytes([original[i] ^ 0xFF]) + original[i + 1 :]):
            with contextlib.suppress(HubError):
                ler_arquivo(arquivo("ruim.xlsx", ruim))


# ---- XLS ------------------------------------------------------------------------


def test_xls(arquivo):
    livro = xlwt.Workbook()
    aba = livro.add_sheet("Dados")
    data = xlwt.easyxf(num_format_str="DD/MM/YYYY")
    for c, v in enumerate(["Região", "Código", "Data", "Valor"]):
        aba.write(0, c, v)
    aba.write_merge(1, 2, 0, 0, "Sul")
    for r in (1, 2, 3):
        aba.write(r, 1, f"00{r}")
        aba.write(r, 2, dt.date(2024, 1, r), data)
        aba.write(r, 3, r + 0.5)
    aba.row(3).hidden = True
    memoria = io.BytesIO()
    livro.save(memoria)

    # A extensão trocada não importa: vale o conteúdo.
    for nome in ("a.xls", "a.xlsx"):
        t = ler_arquivo(arquivo(nome, memoria.getvalue()))
        assert linhas(t) == [
            ["Sul", "001", "2024-01-01", "1.5"],
            ["Sul", "002", "2024-01-02", "2.5"],
            ["", "003", "2024-01-03", "3.5"],
        ]
        assert t.ocultas == {4}
