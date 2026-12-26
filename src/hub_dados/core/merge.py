"""Junta as tabelas já padronizadas."""

import pandas as pd

from ..schema.models import Esquema
from .matcher import chave_extra


def juntar(tabelas: list[tuple[str, pd.DataFrame]], esquema: Esquema) -> tuple[pd.DataFrame, str | None]:
    """Devolve a tabela única e o nome final da coluna de origem (None se desligada)."""
    colunas = [c.nome for c in esquema.colunas]
    do_esquema = set(colunas)
    extras: dict[str, str] = {}  # chave -> nome do primeiro arquivo que trouxe a coluna
    ajustadas = []
    for arquivo, df in tabelas:
        nomes = {c: extras.setdefault(chave_extra(c), c) for c in df.columns if c not in do_esquema}
        ajustadas.append((arquivo, df.rename(columns=nomes)))
    colunas += extras.values()

    origem = esquema.coluna_origem
    while origem and origem.lower() in {c.lower() for c in colunas}:
        origem += "_"

    partes = []
    for arquivo, df in ajustadas:
        parte = df.reindex(columns=colunas, fill_value="")
        if origem:
            parte[origem] = arquivo
        partes.append(parte.astype(object))
    if not partes:
        return pd.DataFrame(columns=colunas + ([origem] if origem else []), dtype=object), origem
    return pd.concat(partes, ignore_index=True), origem
