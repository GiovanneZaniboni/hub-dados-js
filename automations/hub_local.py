"""Sobe uma cópia do Hub em uma porta livre e controla a interface dela pelo navegador."""

import re
import threading
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from fastapi import FastAPI
from playwright.sync_api import Locator, expect

from hub_dados.web.servidor import ENDERECO, abrir_porta, criar_servidor

from .base import Automacao


@contextmanager
def hub_no_ar(app: FastAPI) -> Iterator[str]:
    """Serve o app em segundo plano e devolve o endereço."""
    s = abrir_porta(0)
    servidor = criar_servidor(app)
    linha = threading.Thread(target=servidor.run, kwargs={"sockets": [s]}, daemon=True)
    linha.start()
    try:
        limite = time.monotonic() + 15
        while not servidor.started:
            if time.monotonic() > limite or not linha.is_alive():
                raise RuntimeError("O Hub não iniciou.")
            time.sleep(0.05)
        yield f"http://{ENDERECO}:{s.getsockname()[1]}"
    finally:
        servidor.should_exit = True
        linha.join(10)


class HubLocal(Automacao):
    def abrir(self, url: str) -> None:
        self.page.goto(url)
        expect(self.page.get_by_role("heading", name="Unifique seus dados")).to_be_visible()

    def arquivo(self, nome: str) -> Locator:
        return self.page.get_by_role("list", name="Arquivos enviados").get_by_role("listitem").filter(has_text=nome)

    def enviar_arquivos(self, arquivos: Sequence[Path]) -> None:
        self.enviar(self.page.locator("#arquivos"), arquivos)
        for arquivo in arquivos:
            expect(self.arquivo(arquivo.name)).to_be_visible()

    def unificar(self) -> None:
        self.page.get_by_role("button", name=re.compile("^Unificar")).click()
        expect(self.page.get_by_role("region", name="Resumo")).to_contain_text("Pronto para baixar")

    def metrica(self, nome: str) -> str:
        return self.page.locator(".metric", has=self.page.get_by_text(nome, exact=True)).locator("dd").inner_text()

    def baixar_excel(self, destino: Path) -> Path:
        return self.baixar(self.page.get_by_role("button", name="Baixar Excel final").click, destino)
