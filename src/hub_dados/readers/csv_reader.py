"""Leitor de CSV/TSV/TXT: detecta codificação e delimitador e nunca trunca em silêncio."""

import csv
import io

from ..errors import LeituraError, LimiteError
from ..limits import Limites
from .table import OpcoesLeitura, Tabela, montar_tabela

DELIMITADORES = (";", ",", "\t", "|")
_FIM = "\x00fim-do-arquivo\x00"  # NUL já foi recusado na detecção, então não existe nos dados


def decodificar(conteudo: bytes) -> str:
    """UTF-8 (com ou sem BOM); se não for válido, Windows-1252, o padrão do Excel brasileiro."""
    try:
        return conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            return conteudo.decode("cp1252")
        except UnicodeDecodeError:
            return conteudo.decode("latin-1")


def detectar_delimitador(texto: str) -> str:
    """O delimitador mais consistente nas primeiras linhas, sem contar o que está entre aspas."""
    linhas = [li for li in texto[:200_000].splitlines()[:40] if li.strip()][:20]
    melhor, melhor_nota = ",", 0
    for d in DELIMITADORES:
        # Nos trechos pares de split('"') estamos fora das aspas.
        contagens = [sum(p.count(d) for p in li.split('"')[::2]) for li in linhas]
        if not contagens or contagens[0] == 0:
            continue
        nota = contagens.count(contagens[0]) * 1000 + contagens[0]
        if nota > melhor_nota:
            melhor, melhor_nota = d, nota
    return melhor


def ler_csv(conteudo: bytes, limites: Limites, opcoes: OpcoesLeitura) -> Tabela:
    texto = decodificar(conteudo)
    csv.field_size_limit(limites.max_chars_celula)
    # A linha sentinela denuncia aspas não fechadas: nesse caso ela é engolida pelo último campo.
    leitor = csv.reader(io.StringIO(f"{texto}\n{_FIM}\n", newline=""), delimiter=detectar_delimitador(texto))
    grade: list[list[str]] = []
    numeros: list[int] = []
    inicio = 1
    completo = False
    try:
        for linha in leitor:
            if linha == [_FIM]:
                completo = True
                break
            if linha:
                if len(linha) > limites.max_colunas:
                    raise LimiteError(f"O arquivo excede o limite de {limites.max_colunas} colunas.")
                grade.append(linha)
                numeros.append(inicio)
                if len(grade) > limites.max_linhas_arquivo + 1:
                    raise LimiteError(f"O arquivo excede o limite de {limites.max_linhas_arquivo} linhas.")
            inicio = leitor.line_num + 1
    except csv.Error as e:
        if "field larger" in str(e):
            raise LimiteError(
                f"Uma célula excede o limite de {limites.max_chars_celula} caracteres (ou há aspas não fechadas)."
            ) from e
        raise LeituraError(f"Arquivo CSV malformado perto da linha {leitor.line_num}.") from e
    if not completo:
        raise LeituraError(f"Arquivo CSV malformado: aspas não fechadas a partir da linha {inicio}.")
    return montar_tabela(grade, numeros, limites, opcoes.linha_cabecalho, detectar_cabecalho=False)
