"""Limites defensivos aplicados a todo arquivo de entrada."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Limites:
    max_arquivos: int = 50
    max_bytes_arquivo: int = 100 * 1024 * 1024
    max_linhas_arquivo: int = 1_048_576  # máximo de uma planilha do Excel
    max_linhas_total: int = 2_000_000
    max_colunas: int = 256
    max_celulas_arquivo: int = 60_000_000  # área usada (linhas x colunas)
    max_chars_celula: int = 32_767  # máximo do Excel
    max_chars_cabecalho: int = 255
    max_bytes_descompactados: int = 800 * 1024 * 1024
    max_entradas_zip: int = 2_000


LIMITES = Limites()
