"""Base das automações: navegador configurado, download, upload."""

import os
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import Locator, Page, sync_playwright


@contextmanager
def abrir_pagina(visivel: bool | None = None, timeout_ms: int = 30_000) -> Iterator[Page]:
    """
    Página em um contexto novo e isolado (sem cookies de outras execuções).
    HUB_NAVEGADOR_VISIVEL=1 mostra a janela, útil para criar e depurar automações.
    HUB_NAVEGADOR=caminho usa um Chrome/Edge já instalado em vez do Chromium do Playwright.
    """
    if visivel is None:
        visivel = os.environ.get("HUB_NAVEGADOR_VISIVEL") == "1"
    with sync_playwright() as p:
        navegador = p.chromium.launch(headless=not visivel, executable_path=os.environ.get("HUB_NAVEGADOR") or None)
        try:
            contexto = navegador.new_context(accept_downloads=True, locale="pt-BR")
            contexto.set_default_timeout(timeout_ms)
            yield contexto.new_page()
        finally:
            navegador.close()


class Automacao:
    """Herde desta classe para cada site; deixe os seletores e passos do site na classe filha."""

    def __init__(self, page: Page) -> None:
        self.page = page

    def baixar(self, acao: Callable[[], None], destino: Path) -> Path:
        """Executa a ação que inicia o download e salva em `destino` (nome escolhido aqui, não pelo site)."""
        with self.page.expect_download() as espera:
            acao()
        destino.parent.mkdir(parents=True, exist_ok=True)
        espera.value.save_as(destino)
        if destino.stat().st_size == 0:
            raise RuntimeError(f"O download de {destino.name} veio vazio.")
        return destino

    def enviar(self, campo: Locator, arquivos: Sequence[Path]) -> None:
        """Preenche um <input type="file">."""
        campo.set_input_files([str(a) for a in arquivos])
