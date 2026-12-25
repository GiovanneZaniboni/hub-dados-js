"""Correções opcionais, sempre nesta ordem: linhas vazias, linhas repetidas, preencher vazios."""

import pandas as pd

from ..schema.models import Esquema, Tipo
from ..text import coluna_numerica
from .report import Relatorio


def corrigir(dados: pd.DataFrame, esquema: Esquema, origem: str | None, rel: Relatorio) -> pd.DataFrame:
    regras = esquema.correcoes
    de_dados = [c for c in dados.columns if c != origem]  # a coluna de origem não conta como conteúdo

    if regras.remover_vazias:
        vazias = (dados[de_dados] == "").all(axis=1)
        rel.linhas_vazias_removidas = int(vazias.sum())
        dados = dados[~vazias]
    if regras.remover_duplicadas:
        repetidas = dados.duplicated(subset=de_dados)
        rel.linhas_repetidas_removidas = int(repetidas.sum())
        dados = dados[~repetidas]
    dados = dados.reset_index(drop=True)

    if regras.preencher_vazios:
        tipos = {c.nome: c.tipo for c in esquema.colunas}
        for c in de_dados:
            # Texto em coluna numérica ou de data estragaria somas e ordenação.
            if tipos.get(c, Tipo.TEXTO) is Tipo.TEXTO and not (c not in tipos and coluna_numerica(dados[c])):
                dados[c] = dados[c].where(dados[c] != "", regras.preencher_vazios)

    vazias = dados[de_dados] == ""
    rel.linhas, rel.colunas = dados.shape
    rel.vazias_por_coluna = {c: int(n) for c, n in vazias.sum().items() if n}
    rel.linhas_vazias = int(vazias.all(axis=1).sum())
    rel.linhas_repetidas = int(dados.duplicated(subset=de_dados).sum())
    return dados
