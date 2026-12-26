"""Resultado comum dos leitores e montagem da tabela a partir de uma grade de células."""

import datetime as dt
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

import pandas as pd

from ..errors import LeituraError, LimiteError
from ..limits import Limites
from ..text import cabecalhos_unicos, limpar_celula

LINHAS_BUSCA_CABECALHO = 25
MAX_PREENCHIDAS_MESCLA = 5_000_000


class NumeroNativo(str):
    """Texto vindo de uma célula numérica do Excel: o ponto é sempre decimal, sem ambiguidade."""

    __slots__ = ()


@dataclass(frozen=True)
class OpcoesLeitura:
    aba: str | None = None
    linha_cabecalho: int | None = None


@dataclass
class Tabela:
    """`dados` só tem textos; o índice é o número da linha no arquivo original."""

    dados: pd.DataFrame
    avisos: list[str] = field(default_factory=list)
    ocultas: set[int] = field(default_factory=set)
    aba: str | None = None


def celula_para_texto(valor: object) -> str:
    """Valor nativo do Excel -> texto canônico (datas em ISO, números com ponto)."""
    if valor is None or valor == "":
        return ""
    if isinstance(valor, str):
        return valor
    if isinstance(valor, bool):
        return "TRUE" if valor else "FALSE"
    if isinstance(valor, int):
        return NumeroNativo(valor)
    if isinstance(valor, float):
        # 15 dígitos significativos, como o Excel: 0.30000000000000004 -> 0.3
        texto = format(Decimal(format(valor, ".15g")), "f")
        return NumeroNativo("0" if texto == "-0" else texto)
    if isinstance(valor, dt.datetime):
        valor = (valor + dt.timedelta(microseconds=500_000)).replace(microsecond=0, tzinfo=None)
        if valor.time() == dt.time():
            return valor.date().isoformat()
        return f"{valor.date().isoformat()} {_hora(valor.time())}"
    if isinstance(valor, dt.date):
        return valor.isoformat()
    if isinstance(valor, dt.time):
        return _hora(valor)
    if isinstance(valor, dt.timedelta):
        total = round(valor.total_seconds())
        sinal, total = ("-", -total) if total < 0 else ("", total)
        horas, minutos, segundos = total // 3600, total % 3600 // 60, total % 60
        return f"{sinal}{horas:02d}:{minutos:02d}" + (f":{segundos:02d}" if segundos else "")
    return str(valor)


def _hora(h: dt.time) -> str:
    return h.strftime("%H:%M:%S") if h.second else h.strftime("%H:%M")


def preencher_mescladas(grade: list[list[str]], areas: Iterable[tuple[int, int, int, int]]) -> int:
    """
    Repete o valor nas linhas de baixo de mesclagens verticais (ex.: uma "Região" que agrupa linhas).
    Mesclagens de uma linha só (títulos) são ignoradas. Áreas: (linha1, coluna1, linha2, coluna2), base 0.
    """
    preenchidas = 0
    for l1, c1, l2, c2 in areas:
        if l2 <= l1 or l1 >= len(grade) or c1 >= len(grade[l1]) or grade[l1][c1] == "":
            continue
        topo = grade[l1][c1]
        # Só dentro da área usada: uma mescla da coluna inteira não pode criar um milhão de linhas.
        for linha in grade[l1 + 1 : l2 + 1]:
            for c in range(c1, min(c2 + 1, len(linha))):
                if linha[c] == "":
                    preenchidas += 1
                    if preenchidas > MAX_PREENCHIDAS_MESCLA:
                        raise LimiteError("O arquivo tem células mescladas demais.")
                    linha[c] = topo
    return preenchidas


def _achar_cabecalho(grade: Sequence[Sequence[str]]) -> int:
    """Linha com mais células preenchidas entre as primeiras (pula títulos de relatório)."""
    melhor, posicao = 0, -1
    for i, linha in enumerate(grade[:LINHAS_BUSCA_CABECALHO]):
        n = sum(c != "" for c in linha)
        if n > melhor:
            melhor, posicao = n, i
    return posicao


def montar_tabela(
    grade: list[list[str]],
    numeros: Sequence[int],
    limites: Limites,
    linha_cabecalho: int | None = None,
    detectar_cabecalho: bool = True,
) -> Tabela:
    """
    Grade retangular ou irregular de textos -> Tabela. `numeros` traz a linha original de cada linha.
    Sem `linha_cabecalho`, usa a detecção ou a primeira linha com conteúdo.
    """
    grade = [[_limpar(c, limites) for c in linha] for linha in grade]
    if linha_cabecalho is not None:
        posicao = next((i for i, n in enumerate(numeros) if n == linha_cabecalho), -1)
        if posicao == -1 or not any(grade[posicao]):
            raise LeituraError(f"A linha {linha_cabecalho}, indicada como cabeçalho no esquema, está vazia.")
    elif detectar_cabecalho:
        posicao = _achar_cabecalho(grade)
    else:
        posicao = next((i for i, linha in enumerate(grade) if any(linha)), -1)
    if posicao == -1:
        raise LeituraError("O arquivo está vazio.")

    cabecalho = grade[posicao]
    largura = max(len(linha) for linha in grade[posicao:])
    if largura > limites.max_colunas:
        raise LimiteError(f"O arquivo excede o limite de {limites.max_colunas} colunas.")
    avisos = []
    if largura > len(cabecalho):
        avisos.append(
            f"Há linhas com mais campos que o cabeçalho; {largura - len(cabecalho)} coluna(s) extra(s) criada(s)."
        )
    colunas = cabecalhos_unicos(cabecalho + [""] * (largura - len(cabecalho)), limites.max_chars_cabecalho)

    linhas, indice = [], []
    for linha, numero in zip(grade[posicao + 1 :], numeros[posicao + 1 :], strict=True):
        if any(linha):
            linhas.append(linha + [""] * (largura - len(linha)))
            indice.append(numero)
    if len(linhas) > limites.max_linhas_arquivo:
        raise LimiteError(f"O arquivo excede o limite de {limites.max_linhas_arquivo} linhas.")
    dados = pd.DataFrame(linhas, columns=colunas, index=indice, dtype=object)
    return Tabela(dados, avisos)


def _limpar(valor: str, limites: Limites) -> str:
    return valor if valor == "" or isinstance(valor, NumeroNativo) else limpar_celula(valor, limites)
