import pytest

from hub_dados.errors import LimiteError
from hub_dados.limits import LIMITES
from hub_dados.text import cabecalhos_unicos, chave, coluna_numerica, limpar_celula, linha_de_total


def test_chave():
    assert chave("  Razão Social ") == "razaosocial"
    assert chave("E-mail") == "email"


def test_limpar_celula():
    assert limpar_celula("  a\0b\x07c  ", LIMITES) == "abc"
    assert limpar_celula("l1\nl2", LIMITES) == "l1\nl2"
    with pytest.raises(LimiteError):
        limpar_celula("x" * (LIMITES.max_chars_celula + 1), LIMITES)


def test_cabecalhos_unicos():
    assert cabecalhos_unicos(["A", "a", "", "A", ""], 255) == ["A", "a (2)", "Coluna_3", "A (3)", "Coluna_5"]


@pytest.mark.parametrize(
    ("valores", "esperado"),
    [(["1", "", "2.5"], True), (["007"], False), ([""], False), (["1,5"], False)],
)
def test_coluna_numerica(valores, esperado):
    assert coluna_numerica(valores) is esperado


@pytest.mark.parametrize(
    ("linha", "esperado"),
    [
        (["Total", "1"], True),
        (["", "Subtotal"], True),
        (["Total geral:", "3"], True),
        (["Totais", ""], True),
        (["Total Brasil Ltda", "2"], False),
        (["Ana", "Total"], False),
        (["", ""], False),
    ],
)
def test_linha_de_total(linha, esperado):
    assert linha_de_total(linha) is esperado
