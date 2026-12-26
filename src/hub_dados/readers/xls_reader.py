"""Leitor de .xls (Excel 97-2003), somente valores."""

import os

import xlrd

from ..errors import LeituraError, LimiteError
from ..limits import Limites
from .table import OpcoesLeitura, Tabela, celula_para_texto, montar_tabela, preencher_mescladas


def _valor(celula: xlrd.sheet.Cell, datemode: int) -> object:
    if celula.ctype == xlrd.XL_CELL_DATE:
        try:
            data = xlrd.xldate_as_datetime(celula.value, datemode)
        except (ValueError, OverflowError):
            return celula.value
        return data.time() if 0 <= celula.value < 1 else data
    if celula.ctype == xlrd.XL_CELL_BOOLEAN:
        return bool(celula.value)
    if celula.ctype == xlrd.XL_CELL_ERROR:
        return xlrd.error_text_from_code.get(celula.value, "#ERRO")
    return celula.value


def _abrir(conteudo: bytes) -> xlrd.book.Book:
    try:
        with open(os.devnull, "w") as nulo:
            # formatting_info é o que permite saber as linhas ocultas e as mesclagens.
            return xlrd.open_workbook(file_contents=conteudo, formatting_info=True, logfile=nulo)
    except Exception as e:  # o xlrd deixa escapar erros variados (struct, assert...) em arquivos corrompidos
        raise LeituraError("O .xls está corrompido, protegido por senha ou não contém uma planilha.") from e


def _maior(abas: list[xlrd.sheet.Sheet]) -> xlrd.sheet.Sheet:
    if not abas:
        raise LeituraError("O .xls não contém planilhas.")
    return max(abas, key=lambda a: a.nrows * a.ncols)


def abas_xls(conteudo: bytes) -> tuple[list[str], str]:
    """Nomes das abas, na ordem do arquivo, e a que seria usada por padrão (a maior)."""
    abas = _abrir(conteudo).sheets()
    return [a.name for a in abas], _maior(abas).name


def ler_xls(conteudo: bytes, limites: Limites, opcoes: OpcoesLeitura) -> Tabela:
    livro = _abrir(conteudo)
    abas = livro.sheets()
    if opcoes.aba is not None:
        aba = next((a for a in abas if a.name == opcoes.aba), None)
        if aba is None:
            raise LeituraError(f'A aba "{opcoes.aba}" não existe no arquivo.')
    else:
        aba = _maior(abas)
    if aba.nrows == 0:
        raise LeituraError("A planilha está vazia.")
    if aba.ncols > limites.max_colunas:
        raise LimiteError(f"O arquivo excede o limite de {limites.max_colunas} colunas.")

    grade = [[celula_para_texto(_valor(c, livro.datemode)) for c in aba.row(r)] for r in range(aba.nrows)]
    grade = [linha + [""] * (aba.ncols - len(linha)) for linha in grade]
    # No xlrd os limites finais são exclusivos.
    preenchidas = preencher_mescladas(grade, [(a, c, b - 1, d - 1) for a, b, c, d in aba.merged_cells])

    tabela = montar_tabela(grade, range(1, len(grade) + 1), limites, opcoes.linha_cabecalho)
    tabela.aba = aba.name
    tabela.ocultas = {r + 1 for r, info in aba.rowinfo_map.items() if info.hidden} & set(tabela.dados.index)
    if preenchidas:
        tabela.avisos.append(f"{preenchidas} célula(s) mescladas foram preenchidas repetindo o valor.")
    if len(abas) > 1 and opcoes.aba is None:
        tabela.avisos.append(f'O arquivo tem {len(abas)} abas; foi usada a maior ("{aba.name}").')
    return tabela
