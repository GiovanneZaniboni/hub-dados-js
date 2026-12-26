"""
Coleta de exemplo: usa o app de legacy/web como "site" e baixa uma planilha dele.
Copie este arquivo para criar uma coleta de verdade.
"""

import os
import tempfile
from pathlib import Path

from .base import abrir_pagina
from .hub_web import HubWeb


def main() -> None:
    saida = Path(os.environ.get("HUB_PASTA_SAIDA", "data/saida"))
    with tempfile.TemporaryDirectory() as tmp, abrir_pagina() as page:
        pedidos = Path(tmp) / "pedidos.csv"  # dados fictícios
        pedidos.write_text(
            "cliente;fone;UF;valor total;emissao\nAna Souza;(41) 90000-0001;PR;1.234,50;31/01/2024\n"
            "Bruno Lima;(11) 90000-0002;SP;80,00;02/02/2024\n",
            encoding="utf-8",
        )
        site = HubWeb(page)
        print("Abrindo o site...")
        site.abrir()
        site.enviar_arquivos([pedidos])
        print("Baixando a planilha...")
        baixado = site.exportar(saida / "coleta_exemplo.xlsx")
    print(f"Pronto: {baixado.name}")


if __name__ == "__main__":
    main()
