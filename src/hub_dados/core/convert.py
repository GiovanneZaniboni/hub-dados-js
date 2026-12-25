"""
Conversão de valores para o texto canônico de cada tipo: decimal "1234.5", data "2024-01-31",
data_hora "2024-01-31 12:00:00", booleano "TRUE"/"FALSE". O que não converte mantém o original e é relatado.
"""

import datetime as dt
import re
from collections.abc import Iterable, Sequence
from decimal import Decimal
from typing import Literal

from ..readers.table import NumeroNativo
from ..schema.models import Fonte, Tipo

Separador = Literal["virgula", "ponto", "indefinido"]

_VERDADEIRO = {"true", "verdadeiro", "sim", "s", "1", "yes", "y"}
_FALSO = {"false", "falso", "nao", "não", "n", "0", "no"}
_ISO = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})(?:[T ](\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?)?", re.ASCII)
_BARRAS = re.compile(r"(\d{1,2})([/.-])(\d{1,2})\2(\d{4}|\d{2})(?:,? +(\d{1,2}):(\d{2})(?::(\d{2}))?)?", re.ASCII)

INVALIDO = {
    Tipo.INTEIRO: "não é um número inteiro",
    Tipo.DECIMAL: "não é um número",
    Tipo.DATA: "não é uma data válida",
    Tipo.DATA_HORA: "não é uma data/hora válida",
    Tipo.BOOLEANO: "não é sim/não",
}
AMBIGUO = "número ambíguo (milhar ou decimal?); defina separador_decimal em fontes"
TEM_HORA = "a data tem hora; use o tipo data_hora para mantê-la"


def _sem_moeda(valor: str) -> str:
    texto = re.sub(r"[\s\u00a0\u202f]", "", valor).removeprefix("+")
    negativo = texto.startswith("(") and texto.endswith(")")  # negativo contábil: (1.234,50)
    texto = texto[1:-1] if negativo else texto
    if texto.startswith("-"):
        negativo, texto = not negativo, texto[1:]
    if texto.upper().startswith("R$"):
        texto = texto[2:]
        if texto.startswith("-"):
            negativo, texto = not negativo, texto[1:]
    return f"-{texto}" if negativo else texto


def _pista(texto: str) -> Separador:
    """O que um único valor revela sobre o separador decimal. "1.234" e "1,234" não revelam nada."""
    texto = texto.removeprefix("-")
    if not re.fullmatch(r"[0-9.,]+", texto):
        return "indefinido"
    pontos, virgulas = texto.count("."), texto.count(",")
    if pontos and virgulas:
        return "virgula" if texto.rfind(",") > texto.rfind(".") else "ponto"
    if pontos > 1:
        return "virgula"
    if virgulas > 1:
        return "ponto"
    if pontos + virgulas == 1:
        inteiro, _, fracao = texto.replace(",", ".").partition(".")
        if len(fracao) != 3 or not 1 <= len(inteiro) <= 3 or inteiro.startswith("0"):
            return "ponto" if pontos else "virgula"
    return "indefinido"


def detectar_separador(valores: Iterable[str]) -> Separador:
    """Separador da coluna, se todos os valores que dão pista concordam."""
    pistas = {_pista(_sem_moeda(v)) for v in valores if v and not isinstance(v, NumeroNativo)}
    pistas.discard("indefinido")
    return pistas.pop() if len(pistas) == 1 else "indefinido"


class Conversor:
    def __init__(self, tipo: Tipo, separador: Separador, ordem_data: str) -> None:
        self.tipo = tipo
        self.separador = separador
        self.mes_primeiro = ordem_data == "mes_dia"

    def converter(self, valor: str) -> tuple[str, str | None]:
        """Devolve (texto canônico, None) ou (valor original, motivo)."""
        if valor == "" or self.tipo is Tipo.TEXTO:
            return str(valor), None
        if self.tipo in (Tipo.DECIMAL, Tipo.INTEIRO):
            novo, problema = self._numero(valor)
        elif self.tipo is Tipo.BOOLEANO:
            novo, problema = self._booleano(valor)
        else:
            novo, problema = self._data(valor)
        return (str(valor), problema or INVALIDO[self.tipo]) if novo is None else (novo, None)

    def _numero(self, valor: str) -> tuple[str | None, str | None]:
        nativo = isinstance(valor, NumeroNativo)
        texto = str(valor) if nativo else _sem_moeda(valor)
        separador = "ponto" if nativo else self.separador
        if separador == "indefinido":
            separador = _pista(texto)
            if separador == "indefinido" and re.fullmatch(r"-?[0-9]{1,3}[.,][0-9]{3}", texto):
                return None, AMBIGUO
        decimal, milhar = (",", ".") if separador == "virgula" else (".", ",")
        padrao = rf"-?([0-9]+|[0-9]{{1,3}}(\{milhar}[0-9]{{3}})+)(\{decimal}[0-9]+)?"
        if not re.fullmatch(padrao, texto):
            return None, None
        numero = Decimal(texto.replace(milhar, "").replace(decimal, "."))
        if self.tipo is Tipo.INTEIRO and numero != numero.to_integral_value():
            return None, None
        canonico = format(numero, "f")
        if "." in canonico:
            canonico = canonico.rstrip("0").rstrip(".")
        return ("0" if canonico == "-0" else canonico), None

    def _booleano(self, valor: str) -> tuple[str | None, str | None]:
        v = valor.strip().lower()
        return ("TRUE" if v in _VERDADEIRO else "FALSE" if v in _FALSO else None), None

    def _data(self, valor: str) -> tuple[str | None, str | None]:
        if m := _ISO.fullmatch(valor):
            ano, mes, dia = int(m[1]), int(m[2]), int(m[3])
            hora = m.groups()[3:]
        elif m := _BARRAS.fullmatch(valor):
            dia, mes, ano = int(m[1]), int(m[3]), int(m[4])
            if self.mes_primeiro:
                dia, mes = mes, dia
            if len(m[4]) == 2:
                ano += 2000 if ano < 70 else 1900
            hora = m.groups()[4:]
        else:
            return None, None
        try:
            data = dt.datetime(ano, mes, dia, *(int(h or 0) for h in hora))
        except ValueError:
            return None, None
        if self.tipo is Tipo.DATA_HORA:
            return data.isoformat(sep=" "), None
        if data.time() != dt.time():
            return None, TEM_HORA
        return data.date().isoformat(), None


def converter_coluna(valores: Sequence[str], tipo: Tipo, fonte: Fonte) -> tuple[list[str], list[tuple[int, str]]]:
    """Converte uma coluna de um arquivo. Devolve os valores e [(posição, motivo)] do que não converteu."""
    separador: Separador = "indefinido"
    if tipo in (Tipo.DECIMAL, Tipo.INTEIRO):
        separador = detectar_separador(valores) if fonte.separador_decimal == "auto" else fonte.separador_decimal
    conversor = Conversor(tipo, separador, fonte.ordem_data)
    cache: dict[tuple[type, str], tuple[str, str | None]] = {}
    saida, problemas = [], []
    for i, valor in enumerate(valores):
        k = (type(valor), valor)
        if k not in cache:
            cache[k] = conversor.converter(valor)
        novo, motivo = cache[k]
        saida.append(novo)
        if motivo:
            problemas.append((i, motivo))
    return saida, problemas
