"""
Leitor de .xlsx/.xlsm. Os valores vêm do calamine (rápido); uma passada pelo XML da aba busca o que ele
não informa: linhas ocultas, mesclagens, células de erro e fórmulas sem valor. Macros nunca são abertas.
"""

import io
import posixpath
import re
import zipfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field
from xml.parsers import expat

from python_calamine import CalamineError, CalamineWorkbook

from ..errors import LeituraError, LimiteError
from ..limits import Limites
from .table import OpcoesLeitura, Tabela, celula_para_texto, montar_tabela, preencher_mescladas

_REF = re.compile(r"([A-Za-z]{1,3})([0-9]{1,7})")
_BLOCO = 1 << 20


@dataclass
class _Metadados:
    ocultas: set[int] = field(default_factory=set)
    mescladas: list[tuple[int, int, int, int]] = field(default_factory=list)
    erros: dict[tuple[int, int], str] = field(default_factory=dict)
    formulas_sem_valor: int = 0
    linhas: int = 0
    colunas: int = 0


def _posicao(ref: str) -> tuple[int, int]:
    """ "BC12" -> (11, 54), base 0."""
    m = _REF.fullmatch(ref)
    if not m:
        raise LeituraError("O .xlsx tem uma referência de célula inválida.")
    coluna = 0
    for letra in m[1].upper():
        coluna = coluna * 26 + ord(letra) - 64
    return int(m[2]) - 1, coluna - 1


def _abrir_zip(conteudo: bytes, limites: Limites) -> zipfile.ZipFile:
    try:
        pacote = zipfile.ZipFile(io.BytesIO(conteudo))
    except (zipfile.BadZipFile, ValueError, EOFError, NotImplementedError) as e:
        raise LeituraError("O arquivo não é um .xlsx válido ou está corrompido.") from e
    entradas = pacote.infolist()
    if len(entradas) > limites.max_entradas_zip:
        raise LimiteError("O .xlsx tem arquivos internos demais.")
    if sum(e.file_size for e in entradas) > limites.max_bytes_descompactados:
        raise LimiteError("O .xlsx fica grande demais ao ser descompactado.")
    if len({e.filename for e in entradas}) != len(entradas) or any(e.flag_bits & 1 for e in entradas):
        raise LeituraError("O .xlsx tem estrutura interna inválida ou está protegido.")
    return pacote


def _percorrer_xml(
    pacote: zipfile.ZipFile,
    caminho: str,
    inicio: Callable[[str, dict], None] | None = None,
    fim: Callable[[str], None] | None = None,
    texto: Callable[[str], None] | None = None,
) -> None:
    """Lê o XML em blocos, sem montar árvore. Recusa DTD (XXE, "billion laughs") e confere tamanho e CRC."""

    def recusar_dtd(*_: object) -> None:
        raise LeituraError("O .xlsx contém DTD em um XML interno e foi recusado.")

    parser = expat.ParserCreate()
    parser.buffer_text = True
    parser.StartDoctypeDeclHandler = recusar_dtd
    if inicio:
        parser.StartElementHandler = lambda nome, attrs: inicio(nome.rpartition(":")[2], attrs)
    if fim:
        parser.EndElementHandler = lambda nome: fim(nome.rpartition(":")[2])
    if texto:
        parser.CharacterDataHandler = texto
    try:
        with pacote.open(caminho) as f:
            while bloco := f.read(_BLOCO):
                parser.Parse(bloco, False)
            parser.Parse(b"", True)
    except (expat.ExpatError, zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, KeyError, ValueError) as e:
        # O zipfile usa todos estes para arquivos adulterados (NotImplementedError é um RuntimeError).
        raise LeituraError("O .xlsx tem conteúdo interno corrompido.") from e


def _abas(pacote: zipfile.ZipFile) -> dict[str, str]:
    """Nome da aba -> caminho do XML, só para planilhas de células (gráficos ficam de fora)."""
    nomes = set(pacote.namelist())
    if "xl/workbook.xml" not in nomes:
        raise LeituraError("O .xlsx não contém planilhas.")
    abas: list[tuple[str, str]] = []
    alvos: dict[str, str] = {}

    def ler_aba(tag: str, attrs: dict) -> None:
        if tag == "sheet":
            rid = next((v for k, v in attrs.items() if k.endswith(":id")), "")
            abas.append((attrs.get("name", "Planilha"), rid))

    def ler_relacao(tag: str, attrs: dict) -> None:
        if tag == "Relationship" and attrs.get("Type", "").endswith("/worksheet"):
            alvos[attrs.get("Id", "")] = posixpath.normpath(posixpath.join("/xl", attrs.get("Target", "")))[1:]

    _percorrer_xml(pacote, "xl/workbook.xml", ler_aba)
    if "xl/_rels/workbook.xml.rels" in nomes:
        _percorrer_xml(pacote, "xl/_rels/workbook.xml.rels", ler_relacao)
    achadas = {nome: alvos[rid] for nome, rid in abas if alvos.get(rid) in nomes}
    if not achadas:
        raise LeituraError("O .xlsx não contém planilhas legíveis.")
    return achadas


def _metadados(pacote: zipfile.ZipFile, caminho: str, limites: Limites) -> _Metadados:
    meta = _Metadados()
    linha = coluna = -1
    tipo = ""
    tem_formula = tem_valor = capturando = False
    partes: list[str] = []

    def inicio(tag: str, attrs: dict) -> None:
        nonlocal linha, coluna, tipo, tem_formula, tem_valor, capturando
        if tag == "c":
            ref = attrs.get("r")
            linha, coluna = _posicao(ref) if ref else (linha, coluna + 1)
            tipo = attrs.get("t", "n")
            tem_formula = tem_valor = False
        elif tag in ("v", "is"):
            tem_valor = True
            if coluna >= limites.max_colunas:
                raise LimiteError(f"O arquivo excede o limite de {limites.max_colunas} colunas.")
            if linha >= limites.max_linhas_arquivo:
                raise LimiteError(f"O arquivo excede o limite de {limites.max_linhas_arquivo} linhas.")
            meta.linhas = max(meta.linhas, linha + 1)
            meta.colunas = max(meta.colunas, coluna + 1)
            if tipo == "e":
                capturando = True
                partes.clear()
        elif tag == "f":
            tem_formula = True
        elif tag == "row":
            linha = int(attrs["r"]) - 1 if attrs.get("r", "").isdigit() else linha + 1
            coluna = -1
            if attrs.get("hidden") in ("1", "true"):
                meta.ocultas.add(linha + 1)
        elif tag == "mergeCell" and ":" in attrs.get("ref", ""):
            a, b = attrs["ref"].split(":", 1)
            meta.mescladas.append((*_posicao(a), *_posicao(b)))

    def fim(tag: str) -> None:
        nonlocal capturando
        if tag == "c" and tem_formula and not tem_valor:
            meta.formulas_sem_valor += 1
        elif tag == "v" and capturando:
            meta.erros[linha, coluna] = "".join(partes)
            capturando = False

    def texto(t: str) -> None:
        if capturando:
            partes.append(t)

    _percorrer_xml(pacote, caminho, inicio, fim, texto)
    if meta.linhas * meta.colunas > limites.max_celulas_arquivo:
        raise LimiteError("A área usada da planilha é grande demais (linhas x colunas).")
    return meta


def abas_xlsx(conteudo: bytes, limites: Limites) -> tuple[list[str], str]:
    """Nomes das abas, na ordem do arquivo, e a que seria usada por padrão (a maior)."""
    with _abrir_zip(conteudo, limites) as pacote:
        abas = _abas(pacote)
        return list(abas), _maior(pacote, abas)


def _maior(pacote: zipfile.ZipFile, abas: dict[str, str]) -> str:
    return max(abas, key=lambda n: pacote.getinfo(abas[n]).file_size)


def ler_xlsx(conteudo: bytes, limites: Limites, opcoes: OpcoesLeitura) -> Tabela:
    with _abrir_zip(conteudo, limites) as pacote:
        abas = _abas(pacote)
        if opcoes.aba is not None:
            if opcoes.aba not in abas:
                raise LeituraError(f'A aba "{opcoes.aba}" não existe no arquivo.')
            aba = opcoes.aba
        else:
            aba = _maior(pacote, abas)
        # O calamine também abre estes arquivos; percorrê-los antes valida tamanho real, CRC e ausência de DTD.
        for parte in ("xl/sharedStrings.xml", "xl/styles.xml"):
            if parte in pacote.namelist():
                _percorrer_xml(pacote, parte)
        meta = _metadados(pacote, abas[aba], limites)

    if meta.linhas == 0:
        raise LeituraError("A planilha está vazia.")
    try:
        valores = (
            CalamineWorkbook.from_filelike(io.BytesIO(conteudo)).get_sheet_by_name(aba).to_python(skip_empty_area=False)
        )
    except CalamineError as e:
        raise LeituraError("O .xlsx tem conteúdo interno corrompido.") from e

    grade = [[celula_para_texto(c) for c in linha] for linha in valores]
    for (li, co), erro in meta.erros.items():
        if li < len(grade) and co < len(grade[li]):
            grade[li][co] = erro
    preenchidas = preencher_mescladas(grade, meta.mescladas)

    tabela = montar_tabela(grade, range(1, len(grade) + 1), limites, opcoes.linha_cabecalho)
    tabela.aba = aba
    tabela.ocultas = meta.ocultas & set(tabela.dados.index)
    if preenchidas:
        tabela.avisos.append(f"{preenchidas} célula(s) mescladas foram preenchidas repetindo o valor.")
    if meta.formulas_sem_valor:
        tabela.avisos.append(
            f"{meta.formulas_sem_valor} fórmula(s) sem valor calculado ficaram vazias. "
            "Abra o arquivo no Excel e salve de novo."
        )
    if len(abas) > 1 and opcoes.aba is None:
        tabela.avisos.append(f'O arquivo tem {len(abas)} abas; foi usada a maior ("{aba}").')
    return tabela
