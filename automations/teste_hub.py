"""Teste do Hub de ponta a ponta, em uma cópia separada: não mexe nos arquivos nem no esquema em uso."""

import tempfile
from pathlib import Path

from hub_dados.readers import ler_arquivo
from hub_dados.web import criar_app

from .base import abrir_pagina
from .hub_local import HubLocal, hub_no_ar

ESQUEMA = """nome: teste
colunas:
  - {nome: Nome, sinonimos: [cliente]}
  - {nome: Valor, tipo: decimal, sinonimos: [preco]}
"""


def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        pasta = Path(tmp)
        (pasta / "teste.yaml").write_text(ESQUEMA, encoding="utf-8")
        a, b = pasta / "a.csv", pasta / "b.csv"
        a.write_text("cliente;preco\nAna;1.234,50\n", encoding="utf-8")
        b.write_text("Nome;Valor;cupom\nBia;20,5;X\n", encoding="utf-8")

        print("Iniciando uma cópia do Hub...")
        with hub_no_ar(criar_app(raiz=pasta, pasta_esquemas=pasta)) as url, abrir_pagina() as page:
            hub = HubLocal(page)
            hub.abrir(url)
            print("Enviando 2 planilhas...")
            hub.enviar_arquivos([a, b])
            print("Unificando...")
            hub.unificar()
            baixado = hub.baixar_excel(pasta / "final.xlsx")

        obtido = ler_arquivo(baixado).dados.values.tolist()
        esperado = [["Ana", "1234.5", "", "a.csv"], ["Bia", "20.5", "X", "b.csv"]]
        if obtido != esperado:
            raise SystemExit("FALHOU: o Excel baixado não tem os dados esperados.")
        print("Passou: envio, unificação e download conferidos.")


if __name__ == "__main__":
    main()
