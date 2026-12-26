"""Escrita de .xlsx com tipos reais (números, datas, booleanos) e sem nunca gerar fórmulas."""

import datetime as dt
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from ..core.pipeline import Resultado
from ..errors import LimiteError
from ..schema.models import Tipo
from ..text import coluna_numerica, numero_puro

MAX_LINHAS = 1_048_576
FORMATOS = {Tipo.DATA: "dd/mm/yyyy", Tipo.DATA_HORA: "dd/mm/yyyy hh:mm:ss"}


def _numero(v: str) -> int | float | None:
    # O Excel guarda 15 dígitos; números maiores seguem como texto para não perder precisão.
    if not numero_puro(v) or len(v.lstrip("-0.").replace(".", "")) > 15:
        return None
    numero = Decimal(v)
    return int(numero) if numero == numero.to_integral_value() else float(numero)


def _data(v: str) -> dt.datetime | None:
    try:
        data = dt.datetime.fromisoformat(v)
    except ValueError:
        return None
    return data if data >= dt.datetime(1900, 3, 1) else None  # antes disso o calendário do Excel tem erro


def _booleano(v: str) -> bool | None:
    return {"TRUE": True, "FALSE": False}.get(v)


_NATIVOS: dict[Tipo, Callable[[str], object]] = {
    Tipo.INTEIRO: _numero,
    Tipo.DECIMAL: _numero,
    Tipo.DATA: _data,
    Tipo.DATA_HORA: _data,
    Tipo.BOOLEANO: _booleano,
}


def gravar_xlsx(resultado: Resultado, destino: Path) -> None:
    dados = resultado.dados
    if len(dados) + 1 > MAX_LINHAS:
        raise LimiteError(f"Há linhas demais para um .xlsx (máximo de {MAX_LINHAS - 1}). Use .csv.")

    livro = Workbook(write_only=True)
    aba = livro.create_sheet("Dados Unificados")
    aba.freeze_panes = "A2"
    for i, coluna in enumerate(dados.columns, start=1):
        maior = max([len(coluna), *(len(v) for v in dados.iloc[:100, i - 1])])
        aba.column_dimensions[get_column_letter(i)].width = min(50, max(12, maior + 3))

    def texto(valor: str) -> object:
        # Só "=..." e "#N/A" e afins seriam interpretados pelo openpyxl; o resto pode ir direto (mais rápido).
        if valor[:1] not in ("=", "#"):
            return valor
        celula = WriteOnlyCell(aba, valor)
        celula.data_type = "s"
        return celula

    def conversor(coluna: str) -> Callable[[str], object]:
        tipo = resultado.tipos.get(coluna)
        if tipo is None and coluna_numerica(dados[coluna]):
            tipo = Tipo.DECIMAL
        nativo = _NATIVOS.get(tipo)
        formato = FORMATOS.get(tipo)

        def converter(valor: str) -> object:
            if valor == "":
                return None
            novo = nativo(valor) if nativo else None
            if novo is None:
                return texto(valor)
            if formato:
                celula = WriteOnlyCell(aba, novo)
                celula.number_format = formato
                return celula
            return novo

        return converter

    titulos = []
    for coluna in dados.columns:
        celula = WriteOnlyCell(aba, coluna)
        celula.data_type = "s"
        celula.font = Font(bold=True)
        titulos.append(celula)
    aba.append(titulos)
    conversores = [conversor(c) for c in dados.columns]
    for linha in dados.itertuples(index=False, name=None):
        aba.append([f(v) for f, v in zip(conversores, linha, strict=True)])
    livro.save(destino)
