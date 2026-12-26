"""Escolha do leitor. O formato real é decidido pelo conteúdo, não pela extensão."""

from pathlib import Path

from ..errors import LeituraError, LimiteError
from ..limits import LIMITES, Limites
from .csv_reader import ler_csv
from .table import OpcoesLeitura, Tabela
from .xls_reader import abas_xls, ler_xls
from .xlsx_reader import abas_xlsx, ler_xlsx

EXTENSOES_EXCEL = frozenset({".xlsx", ".xlsm", ".xls"})
EXTENSOES_TEXTO = frozenset({".csv", ".tsv", ".txt"})
EXTENSOES = EXTENSOES_EXCEL | EXTENSOES_TEXTO

_OLE = bytes.fromhex("d0cf11e0a1b11ae1")


def _binario(conteudo: bytes) -> bool:
    return b"\x00" in conteudo or conteudo.startswith((b"PK", b"%PDF", b"MZ", b"\x7fELF"))


def _carregar(caminho: Path, limites: Limites) -> tuple[str, bytes]:
    """Valida extensão e tamanho; devolve (extensão, conteúdo)."""
    ext = caminho.suffix.lower()
    if ext == ".xlsb":
        raise LeituraError("O formato .xlsb não é suportado. Abra no Excel e salve como .xlsx.")
    if ext not in EXTENSOES:
        raise LeituraError(f"Formato {ext or '(sem extensão)'} não suportado. Use .xlsx, .xls, .csv, .tsv ou .txt.")
    try:
        # O tamanho é verificado antes de carregar o conteúdo.
        if caminho.stat().st_size > limites.max_bytes_arquivo:
            raise LimiteError(f"O arquivo excede o limite de {limites.max_bytes_arquivo // 1024 // 1024} MB.")
        return ext, caminho.read_bytes()
    except OSError as e:
        raise LeituraError(f"Não foi possível abrir o arquivo: {e.strerror or e}.") from e


def listar_abas(caminho: str | Path, limites: Limites = LIMITES) -> tuple[list[str], str | None]:
    """Abas de um Excel e a usada por padrão. Arquivos de texto não têm abas: ([], None)."""
    ext, conteudo = _carregar(Path(caminho), limites)
    if ext in EXTENSOES_EXCEL and conteudo.startswith(b"PK"):
        return abas_xlsx(conteudo, limites)
    if ext in EXTENSOES_EXCEL and conteudo.startswith(_OLE):
        return abas_xls(conteudo)
    return [], None


def ler_arquivo(caminho: str | Path, opcoes: OpcoesLeitura | None = None, limites: Limites = LIMITES) -> Tabela:
    opcoes = opcoes or OpcoesLeitura()
    ext, conteudo = _carregar(Path(caminho), limites)

    if ext in EXTENSOES_TEXTO:
        if _binario(conteudo):
            raise LeituraError("O conteúdo não parece um arquivo de texto delimitado.")
        return ler_csv(conteudo, limites, opcoes)

    if conteudo.startswith(b"PK"):
        return ler_xlsx(conteudo, limites, opcoes)
    if conteudo.startswith(_OLE):
        return ler_xls(conteudo, limites, opcoes)
    if conteudo[:512].removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"<"):
        raise LeituraError(
            f"O arquivo {ext} é na verdade uma página HTML/XML (comum em exportações de sistemas). "
            "Abra no Excel e salve como .xlsx."
        )
    if _binario(conteudo):
        raise LeituraError(f"O arquivo {ext} não é uma planilha do Excel válida.")
    tabela = ler_csv(conteudo, limites, opcoes)
    tabela.avisos.append(f"O arquivo {ext} era um texto delimitado, não uma planilha; foi lido como CSV.")
    return tabela
