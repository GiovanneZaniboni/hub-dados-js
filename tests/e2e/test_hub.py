"""O Hub no navegador, do envio ao download."""

import re

import openpyxl
import pytest

pytest.importorskip("playwright")

from playwright.sync_api import expect

from automations.base import abrir_pagina
from automations.coleta_exemplo import main as coletar
from automations.hub_local import HubLocal, hub_no_ar
from automations.teste_hub import main as testar_hub
from hub_dados.web import criar_app

pytestmark = pytest.mark.e2e

YAML = """# comentário
nome: vendas
colunas:
  - {nome: Nome, sinonimos: [cliente]}
  - {nome: Data, tipo: data, sinonimos: [emissao]}
"""


@pytest.fixture
def hub(tmp_path):
    esquemas = tmp_path / "esquemas"
    esquemas.mkdir()
    (esquemas / "vendas.yaml").write_text(YAML, encoding="utf-8")
    with hub_no_ar(criar_app(raiz=tmp_path, pasta_esquemas=esquemas)) as url, abrir_pagina() as page:
        problemas = []
        page.on("pageerror", lambda e: problemas.append(str(e)))
        page.on("console", lambda m: problemas.append(m.text) if "Content Security Policy" in m.text else None)
        h = HubLocal(page)
        h.abrir(url)
        yield h
        assert problemas == []


def test_fluxo_completo(hub, tmp_path):
    page = hub.page
    wb = openpyxl.Workbook()
    wb.active.title = "Vendas"
    for linha in (
        ["cliente", "emissao"],
        ["Ana", "31/01/2024"],
        ["<img src=x onerror=alert(1)>", "99/99/2024"],
        ["Total", ""],
    ):
        wb.active.append(linha)
    outra = wb.create_sheet("Outra")
    outra.append(["Nome", "cupom"])
    outra.append(["Bia", "X1"])
    wb.save(tmp_path / "loja.xlsx")

    hub.enviar_arquivos([tmp_path / "loja.xlsx"])
    page.get_by_label("Outra").check()
    hub.unificar()
    assert (hub.metrica("Linhas unificadas"), hub.metrica("Arquivos processados")) == ("4", "1")

    alertas = page.get_by_role("list", name="Alertas")
    expect(alertas).to_contain_text('Linha 3, coluna "emissao": não é uma data válida')
    alertas.get_by_role("button", name="Remover e refazer").click()
    expect(page.locator("tbody tr")).to_have_count(3)
    expect(page.get_by_role("cell", name="31/01/2024")).to_be_visible()

    # Liga a coluna extra a uma do esquema, refaz e salva no YAML.
    page.get_by_label("Ligar cupom a uma coluna do esquema").select_option("Nome")
    expect(page.get_by_text("Feito com a configuração anterior")).to_be_visible()
    hub.unificar()
    expect(page.get_by_label(re.compile("Ligar cupom"))).to_have_count(0)
    page.get_by_role("button", name="Salvar no esquema").click()
    expect(page.get_by_text("Sinônimos salvos no esquema.")).to_be_attached()
    salvo = (tmp_path / "esquemas" / "vendas.yaml").read_text(encoding="utf-8")
    assert "# comentário" in salvo and "[cliente, cupom]" in salvo

    planilha = openpyxl.load_workbook(hub.baixar_excel(tmp_path / "final.xlsx")).active
    assert planilha.max_row == 4

    page.reload()  # os arquivos continuam no Hub
    expect(hub.arquivo("loja.xlsx")).to_be_visible()
    page.get_by_role("button", name="Limpar tudo").click()
    page.get_by_role("button", name="Clique de novo para apagar").click()
    expect(hub.arquivo("loja.xlsx")).to_have_count(0)


def test_editor_recusa_sinonimo_repetido(hub):
    page = hub.page
    page.get_by_role("button", name="Editar sinônimos").click()
    page.get_by_label("Novo sinônimo de Data").fill("Cliente")
    page.get_by_role("button", name="Salvar no esquema").click()
    expect(page.get_by_role("dialog").get_by_role("alert")).to_contain_text("liente")
    page.get_by_role("button", name="Remover Cliente de Data").click()
    page.get_by_label("Novo sinônimo de Data").fill("dia")
    page.get_by_role("button", name="Usar só agora").click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    expect(page.get_by_role("list", name="Colunas e sinônimos")).to_contain_text("dia")


def test_automacoes_registradas(tmp_path, monkeypatch):
    monkeypatch.setenv("HUB_PASTA_SAIDA", str(tmp_path))
    coletar()
    assert (tmp_path / "coleta_exemplo.xlsx").is_file()
    testar_hub()
