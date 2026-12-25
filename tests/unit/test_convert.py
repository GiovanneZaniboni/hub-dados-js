import pytest

from hub_dados.core.convert import AMBIGUO, TEM_HORA, Conversor, converter_coluna, detectar_separador
from hub_dados.readers import NumeroNativo
from hub_dados.schema.models import Fonte, Tipo

FONTE = Fonte(arquivo="*")


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        ("1.234,50", "1234.5"),
        ("1,234.50", "1234.5"),
        ("1234.5", "1234.5"),
        ("1.234.567", "1234567"),
        ("R$ 1.234,50", "1234.5"),
        ("-R$ 5,00", "-5"),
        ("(12,50)", "-12.5"),
        ("0,125", "0.125"),
        ("0010", "10"),
        ("100", "100"),
        ("0", "0"),
        ("-0,00", "0"),
        ("12345678901234567890,12", "12345678901234567890.12"),
    ],
)
def test_decimal(valor, esperado):
    assert converter_coluna([valor], Tipo.DECIMAL, FONTE) == ([esperado], [])


@pytest.mark.parametrize("valor", ["abc", "1.23,45.6", "12.34,5", "1,2,3", "12%", "=1+1", "١٢", "--5", "1e5"])
def test_decimal_invalido_mantem_o_original(valor):
    valores, problemas = converter_coluna([valor], Tipo.DECIMAL, FONTE)
    assert valores == [valor]
    assert len(problemas) == 1


def test_milhar_ambiguo_usa_o_resto_da_coluna_ou_e_relatado():
    assert converter_coluna(["1.234", "10,5"], Tipo.DECIMAL, FONTE)[0] == ["1234", "10.5"]
    assert converter_coluna(["1.234", "10.5"], Tipo.DECIMAL, FONTE)[0] == ["1.234", "10.5"]
    assert converter_coluna(["1.234", "7"], Tipo.DECIMAL, FONTE) == (["1.234", "7"], [(0, AMBIGUO)])
    virgula = Fonte(arquivo="*", separador_decimal="virgula")
    assert converter_coluna(["1.234"], Tipo.DECIMAL, virgula) == (["1234"], [])


def test_numero_nativo_do_excel_nunca_e_ambiguo():
    virgula = Fonte(arquivo="*", separador_decimal="virgula")
    for fonte in (FONTE, virgula):
        assert converter_coluna([NumeroNativo("1.234")], Tipo.DECIMAL, fonte) == (["1.234"], [])
    # Mesmo texto, origens diferentes: o cache não pode confundir os dois.
    assert converter_coluna([NumeroNativo("1.234"), "1.234"], Tipo.DECIMAL, virgula)[0] == ["1.234", "1234"]


def test_pistas_conflitantes_nao_decidem():
    assert detectar_separador(["1,5", "1.5"]) == "indefinido"


def test_inteiro():
    assert converter_coluna(["10,00", "10,5"], Tipo.INTEIRO, FONTE)[0] == ["10", "10,5"]


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        ("31/12/2024", "2024-12-31"),
        ("1/2/24", "2024-02-01"),
        ("31-12-2024", "2024-12-31"),
        ("31.12.1999", "1999-12-31"),
        ("2024-12-31", "2024-12-31"),
        ("2024-12-31 00:00:00", "2024-12-31"),
    ],
)
def test_data(valor, esperado):
    assert Conversor(Tipo.DATA, "indefinido", "dia_mes").converter(valor) == (esperado, None)


def test_data_invalida_e_com_hora():
    c = Conversor(Tipo.DATA, "indefinido", "dia_mes")
    for valor in ("12/31/2024", "30/02/2024", "31/12-2024", "ontem", "45292"):
        assert c.converter(valor)[0] == valor
        assert c.converter(valor)[1]
    assert c.converter("31/12/2024 10:30") == ("31/12/2024 10:30", TEM_HORA)
    assert Conversor(Tipo.DATA, "indefinido", "mes_dia").converter("12/31/2024")[0] == "2024-12-31"
    assert Conversor(Tipo.DATA_HORA, "indefinido", "dia_mes").converter("31/12/2024 10:30")[0] == "2024-12-31 10:30:00"


def test_booleano_e_texto():
    c = Conversor(Tipo.BOOLEANO, "indefinido", "dia_mes")
    assert [c.converter(v)[0] for v in ("Sim", "não", "TRUE", "0", "talvez")] == [
        "TRUE",
        "FALSE",
        "TRUE",
        "FALSE",
        "talvez",
    ]
    assert converter_coluna(["007", "1.234,50"], Tipo.TEXTO, FONTE) == (["007", "1.234,50"], [])
