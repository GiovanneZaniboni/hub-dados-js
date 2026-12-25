"""Automação do app web antigo (legacy/web). Serve de modelo para automatizar outros sites."""

from collections.abc import Sequence
from pathlib import Path

from playwright.sync_api import expect

from .base import Automacao

PAGINA = Path(__file__).resolve().parents[1] / "legacy" / "web" / "index.html"
ROTULOS = {".xlsx": "Excel", ".csv": "CSV", ".json": "JSON", ".sql": "SQL"}


class HubWeb(Automacao):
    def abrir(self) -> None:
        self.page.goto(PAGINA.as_uri())

    def enviar_modelo(self, arquivo: Path) -> None:
        self.enviar(self.page.locator("#model-input"), [arquivo])
        expect(self.page.get_by_role("button", name=f"Remover o modelo {arquivo.name}")).to_be_visible()

    def enviar_arquivos(self, arquivos: Sequence[Path]) -> None:
        self.enviar(self.page.locator("#files-input"), arquivos)
        for arquivo in arquivos:
            expect(self.page.get_by_role("button", name=f"Remover {arquivo.name} da fila")).to_be_visible()

    def exportar(self, destino: Path) -> Path:
        botao = self.page.get_by_role("button", name=f"Exportar em {ROTULOS[destino.suffix]}", exact=True)
        return self.baixar(botao.click, destino)
