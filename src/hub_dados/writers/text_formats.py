"""CSV, JSON e SQL (SQLite). Números usam ponto decimal e datas usam ISO."""

import csv
import json
import re
from collections.abc import Iterator
from pathlib import Path

from ..core.pipeline import Resultado

_PARECE_NUMERO = re.compile(r"[+-]?[0-9]+([.,][0-9]+)?")
LOTE_SQL = 500


def csv_seguro(valor: str) -> str:
    """Neutraliza injeção de fórmula no Excel/LibreOffice, preservando números como "-5"."""
    if valor and valor[0] in "=+-@\t\r" and not _PARECE_NUMERO.fullmatch(valor):
        return f"'{valor}"
    return valor


def _linhas(resultado: Resultado) -> Iterator[tuple[str, ...]]:
    return resultado.dados.itertuples(index=False, name=None)


def gravar_csv(resultado: Resultado, destino: Path) -> None:
    """UTF-8 com BOM, ";" e aspas em tudo: abre direto no Excel em português."""
    with destino.open("w", encoding="utf-8-sig", newline="") as f:
        escritor = csv.writer(f, delimiter=";", quoting=csv.QUOTE_ALL, lineterminator="\r\n")
        escritor.writerow([csv_seguro(c) for c in resultado.dados.columns])
        escritor.writerows([csv_seguro(v) for v in linha] for linha in _linhas(resultado))


def gravar_json(resultado: Resultado, destino: Path) -> None:
    colunas = list(resultado.dados.columns)
    with destino.open("w", encoding="utf-8") as f:
        f.write("[")
        for i, linha in enumerate(_linhas(resultado)):
            f.write(",\n" if i else "\n")
            f.write(json.dumps(dict(zip(colunas, linha, strict=True)), ensure_ascii=False))
        f.write("\n]\n")


def sql_identificador(nome: str) -> str:
    return '"' + nome.replace("\0", "").replace('"', '""') + '"'


def sql_texto(valor: str) -> str:
    return "'" + valor.replace("\0", "").replace("'", "''") + "'"


def gravar_sql(resultado: Resultado, destino: Path, tabela: str = "dados_unificados") -> None:
    """Script SQLite. Todas as colunas são TEXT, para preservar zeros à esquerda."""
    colunas = list(resultado.dados.columns)
    existentes = {c.lower() for c in colunas}
    pk = "id"
    while pk in existentes:
        pk = f"_{pk}"
    nomes = ", ".join(map(sql_identificador, colunas))
    with destino.open("w", encoding="utf-8", newline="\n") as f:
        f.write("-- Hub de Dados: script compatível com SQLite\n")
        definicoes = [f"  {sql_identificador(pk)} INTEGER PRIMARY KEY AUTOINCREMENT"]
        definicoes += [f"  {sql_identificador(c)} TEXT" for c in colunas]
        f.write(f"CREATE TABLE IF NOT EXISTS {sql_identificador(tabela)} (\n" + ",\n".join(definicoes) + "\n);\n")
        lote: list[str] = []

        def descarregar() -> None:
            if lote:
                f.write(f"\nINSERT INTO {sql_identificador(tabela)} ({nomes}) VALUES\n" + ",\n".join(lote) + ";\n")
                lote.clear()

        for linha in _linhas(resultado):
            lote.append("(" + ", ".join(map(sql_texto, linha)) + ")")
            if len(lote) >= LOTE_SQL:
                descarregar()
        descarregar()
