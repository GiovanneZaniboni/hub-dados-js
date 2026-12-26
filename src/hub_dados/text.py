"""Normalização de textos, cabeçalhos e números."""

import re
import unicodedata
from collections.abc import Iterable, Sequence

from .errors import LimiteError
from .limits import Limites

# Caracteres de controle (exceto TAB, LF, CR), separadores de linha Unicode e não-caracteres.
_INSEGUROS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u2028\u2029\ufffe\uffff]")
_NUMERO_PURO = re.compile(r"-?(0|[1-9][0-9]{0,14})(\.[0-9]+)?")
_ROTULO_TOTAL = re.compile(r"(sub[\s-]?)?(total|totais)(\s+(geral|final))?\s*:?", re.IGNORECASE)


def chave(valor: str) -> str:
    """Forma usada para comparar cabeçalhos: minúsculas, sem acentos, só letras e números."""
    decomposto = unicodedata.normalize("NFD", valor.strip().lower())
    return re.sub(r"[^a-z0-9]", "", decomposto)


def limpar_celula(valor: str, limites: Limites) -> str:
    """Remove caracteres de controle e espaços nas pontas."""
    limpo = _INSEGUROS.sub("", valor).strip()
    if len(limpo) > limites.max_chars_celula:
        raise LimiteError(f"Uma célula excede o limite de {limites.max_chars_celula} caracteres.")
    return limpo


def cabecalhos_unicos(brutos: Iterable[str], max_chars: int) -> list[str]:
    """Gera nomes não vazios e únicos: "" vira "Coluna_N" e repetidos viram "Nome (2)"."""
    usados: set[str] = set()
    saida = []
    for i, bruto in enumerate(brutos, start=1):
        base = re.sub(r"\s+", " ", _INSEGUROS.sub("", bruto)).strip()[:max_chars] or f"Coluna_{i}"
        nome, n = base, 2
        while nome.lower() in usados:
            nome, n = f"{base} ({n})", n + 1
        usados.add(nome.lower())
        saida.append(nome)
    return saida


def numero_puro(valor: str) -> bool:
    """Sem zeros à esquerda, até 15 dígitos inteiros e ponto decimal."""
    return _NUMERO_PURO.fullmatch(valor) is not None


def coluna_numerica(valores: Iterable[str]) -> bool:
    """Verdadeiro se há valores e todos os não vazios são números puros."""
    achou = False
    for v in valores:
        if v == "":
            continue
        if not numero_puro(v):
            return False
        achou = True
    return achou


def linha_de_total(linha: Sequence[str]) -> bool:
    """O primeiro texto da linha é só "Total", "Subtotal", "Total geral"... (não pega "Total Brasil Ltda")."""
    primeiro = next((c for c in linha if c != ""), "")
    return len(primeiro) <= 20 and _ROTULO_TOTAL.fullmatch(primeiro) is not None
