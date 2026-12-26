"""
Exemplo completo: enviar planilhas a um site, baixar o resultado e unificá-lo com o Hub em Python.

    python -m automations.exemplo_fluxo

Usa o app de legacy/web como "site", então funciona sem internet e sem senha.
"""

import logging
import tempfile
from pathlib import Path

from hub_dados import HubError, carregar_esquema, unificar
from hub_dados.logs import configurar_logs
from hub_dados.schema import localizar_esquema
from hub_dados.writers import gravar

from .base import abrir_pagina
from .hub_web import HubWeb

log = logging.getLogger("hub_dados.automacao")


def executar(entradas: list[Path], pasta_download: Path, saida: Path, esquema: str = "padrao") -> Path:
    # 1) Navegador: envia os arquivos e baixa a planilha gerada pelo site.
    with abrir_pagina() as page:
        site = HubWeb(page)
        site.abrir()
        site.enviar_arquivos(entradas)
        baixado = site.exportar(pasta_download / "exportacao_site.xlsx")
    log.info("Baixado: %s", baixado.name)

    # 2) Python: padroniza pelo esquema e grava.
    resultado = unificar([baixado], carregar_esquema(localizar_esquema(esquema)))
    if resultado.relatorio.rejeitados:
        raise HubError("O arquivo baixado foi rejeitado; veja o log.")
    return gravar(resultado, saida)


def main() -> None:
    configurar_logs()
    with tempfile.TemporaryDirectory() as tmp:
        pasta = Path(tmp)
        entrada = pasta / "vendas_exemplo.csv"  # dados fictícios
        entrada.write_text(
            "cliente;cidade;valor total;data\nAna Souza;Curitiba;1.234,50;31/01/2024\n", encoding="utf-8"
        )
        destino = executar([entrada], pasta / "downloads", Path("data/saida/exemplo_playwright.xlsx"))
    log.info("Pronto: %s", destino)


if __name__ == "__main__":
    main()
