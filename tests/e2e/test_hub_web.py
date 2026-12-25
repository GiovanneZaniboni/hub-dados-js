"""Navegador real contra legacy/web: exercita upload e download e compara a versão antiga com a nova."""

import json

import pytest

pytest.importorskip("playwright", reason='instale com: pip install -e ".[automation]"')

from automations.base import abrir_pagina
from automations.exemplo_fluxo import executar
from automations.hub_web import HubWeb
from hub_dados import unificar
from hub_dados.readers import ler_arquivo
from hub_dados.writers import gravar

pytestmark = pytest.mark.e2e


def test_versao_python_equivale_ao_app_web(arquivo, esquema, tmp_path):
    modelo = arquivo("modelo.csv", "Nome;E-mail;Cidade;Valor\n")
    entradas = [
        arquivo("loja_a.csv", "cliente;email;cidade;preco\nAna;ana@x.com;Curitiba;120\nBruno;b@x.com;;85\n"),
        arquivo("loja_b.csv", "Nome;Email;Cidade;Valor;Observação\nCarla;c@x.com;Recife;007;=1+1\n"),
    ]
    with abrir_pagina() as page:
        site = HubWeb(page)
        site.abrir()
        site.enviar_modelo(modelo)
        site.enviar_arquivos(entradas)
        web_json = site.exportar(tmp_path / "web" / "r.json")
        web_xlsx = site.exportar(tmp_path / "web" / "r.xlsx")

    # Mesmas regras do app antigo: tudo texto, com os sinônimos equivalentes.
    e = esquema(
        {"nome": "Nome", "sinonimos": ["cliente"]}, "E-mail", "Cidade", {"nome": "Valor", "sinonimos": ["preco"]}
    )
    resultado = unificar(entradas, e)
    python_json = gravar(resultado, tmp_path / "python.json")
    assert json.loads(python_json.read_text("utf-8")) == json.loads(web_json.read_text("utf-8"))
    assert ler_arquivo(web_xlsx).dados.values.tolist() == resultado.dados.values.tolist()


def test_exemplo_de_automacao(arquivo, tmp_path):
    esquema = arquivo("e.yaml", "nome: t\ncolunas:\n  - {nome: Nome, sinonimos: [cliente]}\n")
    entrada = arquivo("v.csv", "cliente\nAna\n")
    saida = executar([entrada], tmp_path / "downloads", tmp_path / "final.csv", str(esquema))
    assert '"Ana"' in saida.read_text("utf-8-sig")
