from pathlib import Path

import pytest
from pydantic import ValidationError

from hub_dados.errors import EsquemaError
from hub_dados.schema import carregar_esquema, localizar_esquema

PASTA = Path(__file__).parents[2] / "config" / "schemas"


@pytest.mark.parametrize("caminho", sorted(PASTA.glob("*.y*ml")), ids=lambda p: p.name)
def test_esquemas_do_projeto_sao_validos(caminho):
    assert carregar_esquema(caminho).colunas


def test_sinonimo_ambiguo_e_recusado(esquema):
    with pytest.raises(ValidationError, match="Contato"):
        esquema({"nome": "Nome", "sinonimos": ["contato"]}, {"nome": "Telefone", "sinonimos": ["Contato"]})
    with pytest.raises(ValidationError, match="serve para"):
        esquema({"nome": "Nome", "sinonimos": ["telefone"]}, "Telefone")


def test_nomes_equivalentes_e_destino_desconhecido_sao_recusados(esquema):
    with pytest.raises(ValidationError, match="equivale"):
        esquema("E-mail", "email")
    with pytest.raises(ValidationError, match="não é uma coluna"):
        esquema("Nome", fontes=[{"arquivo": "*", "renomear": {"x": "Nme"}}])


@pytest.mark.parametrize(
    ("yaml", "trecho"),
    [
        ("nome: x\ncolunas: [{nome: A, tpo: texto}]", "tpo"),
        ("nome: x\nnome: y\ncolunas: [{nome: A}]", "repetida"),
        ("nome: x\ncolunas: [{nome: A, tipo: data, padrao: ontem}]", "padrão"),
        ("nome: x\ncolunas: []", "colunas"),
        ("", "vazio"),
        ("a: [", "YAML"),
    ],
)
def test_erros_claros_no_yaml(arquivo, yaml, trecho):
    with pytest.raises(EsquemaError, match=trecho):
        carregar_esquema(arquivo("e.yaml", yaml))


def test_localizar(tmp_path, monkeypatch):
    monkeypatch.chdir(PASTA.parents[1])
    assert localizar_esquema("padrao").name == "padrao.yaml"
    with pytest.raises(EsquemaError, match="não encontrado"):
        localizar_esquema("inexistente")


def test_fonte_ignora_maiusculas_e_vale_a_primeira(esquema):
    e = esquema("A", fontes=[{"arquivo": "crm_*.xlsx", "aba": "X"}, {"arquivo": "*", "aba": "Y"}])
    assert e.fonte_para("CRM_jan.XLSX").aba == "X"
    assert e.fonte_para("outro.csv").aba == "Y"
