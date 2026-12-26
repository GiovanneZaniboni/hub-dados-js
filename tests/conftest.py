"""Auxiliares dos testes. Os esquemas são criados aqui, para não depender de config/schemas/padrao.yaml."""

import zipfile
from pathlib import Path

import pytest

from hub_dados.schema import Esquema

NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


@pytest.fixture
def esquema():
    def criar(*colunas, **opcoes) -> Esquema:
        lista = [{"nome": c} if isinstance(c, str) else c for c in colunas]
        return Esquema.model_validate({"nome": "teste", "colunas": lista, **opcoes})

    return criar


@pytest.fixture
def arquivo(tmp_path: Path):
    def criar(nome: str, conteudo: str | bytes) -> Path:
        caminho = tmp_path / nome
        caminho.write_bytes(conteudo.encode() if isinstance(conteudo, str) else conteudo)
        return caminho

    return criar


@pytest.fixture
def xlsx_manual(tmp_path: Path):
    """Monta um .xlsx à mão, para testar o leitor sem depender do escritor."""

    def criar(linhas: str, nome: str = "manual.xlsx", depois: str = "", extras: dict[str, str] | None = None) -> Path:
        partes = {
            "_rels/.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{NS_R}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
            "xl/workbook.xml": f'<workbook {NS} xmlns:r="{NS_R}"><sheets>'
            '<sheet name="Dados" sheetId="1" r:id="rId1"/></sheets></workbook>',
            "xl/_rels/workbook.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
            f'relationships"><Relationship Id="rId1" Type="{NS_R}/worksheet" Target="worksheets/sheet1.xml"/>'
            "</Relationships>",
            "xl/worksheets/sheet1.xml": f"<worksheet {NS}><sheetData>{linhas}</sheetData>{depois}</worksheet>",
            **(extras or {}),
        }
        caminho = tmp_path / nome
        with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as z:
            for parte, xml in partes.items():
                z.writestr(parte, xml)
        return caminho

    return criar
