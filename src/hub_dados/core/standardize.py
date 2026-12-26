"""Aplica o esquema a uma tabela: liga colunas, converte tipos e resolve conflitos."""

import pandas as pd

from ..errors import PadronizacaoError
from ..readers import Tabela
from ..schema.models import Esquema, Fonte, Tipo
from ..text import linha_de_total
from .convert import converter_coluna
from .matcher import Ligacao, ligar_colunas
from .report import RelatorioArquivo


def _filtrar_linhas(tabela: Tabela, esquema: Esquema, rel: RelatorioArquivo) -> pd.DataFrame:
    dados = tabela.dados
    totais = {
        n for n, li in zip(dados.index, dados.itertuples(index=False, name=None), strict=True) if linha_de_total(li)
    }
    rel.linhas_lidas, rel.linhas_ocultas, rel.linhas_de_total = len(dados), len(tabela.ocultas), len(totais)
    fora: set[int] = set()
    if esquema.linhas.ocultas == "descartar":
        fora |= tabela.ocultas
    if esquema.linhas.totais == "descartar":
        fora |= totais
    return dados[~dados.index.isin(fora)] if fora else dados


def padronizar(tabela: Tabela, esquema: Esquema, fonte: Fonte, rel: RelatorioArquivo) -> pd.DataFrame:
    """
    Devolve só textos canônicos, com todas as colunas do esquema (na ordem dele) seguidas das extras.
    Preenche `rel` com tudo que foi ajustado, descartado ou não convertido.
    """
    rel.aba = tabela.aba
    rel.avisos.extend(tabela.avisos)
    ligacoes, avisos = ligar_colunas(list(tabela.dados.columns), esquema, fonte)
    rel.colunas, rel.avisos = ligacoes, rel.avisos + avisos

    destinos = {x.destino for x in ligacoes}
    rel.colunas_ausentes = [c.nome for c in esquema.colunas if c.nome not in destinos]
    faltando = [n for n in rel.colunas_ausentes if esquema.coluna(n).obrigatoria]
    if faltando:
        raise PadronizacaoError(f"Falta(m) coluna(s) obrigatória(s): {', '.join(faltando)}.")

    dados = _filtrar_linhas(tabela, esquema, rel)
    rel.linhas_usadas = len(dados)

    tipos = {c.nome: c.tipo for c in esquema.colunas}
    prontas: dict[str, list[str]] = {}
    origens: dict[str, str] = {}
    # Uma ligação feita à mão em "renomear" vence as automáticas quando há conflito (sort é estável).
    for x in sorted(ligacoes, key=lambda x: x.como != "renomeada"):
        if x.destino is None:
            continue
        valores, problemas = converter_coluna(dados[x.origem].tolist(), tipos.get(x.destino, Tipo.TEXTO), fonte)
        for i, motivo in problemas:
            rel.valores_invalidos.registrar(int(dados.index[i]), x.origem, motivo)
        if x.destino not in prontas:
            prontas[x.destino], origens[x.destino] = valores, x.origem
        else:
            _combinar(prontas[x.destino], valores, x, origens[x.destino], dados.index, rel)

    for c in esquema.colunas:
        valores = prontas.get(c.nome) or [""] * len(dados)
        if c.obrigatoria and (vazios := valores.count("")):
            rel.avisos.append(f'A coluna obrigatória "{c.nome}" tem {vazios} célula(s) vazia(s).')
        if c.padrao:
            # O padrão já foi validado na carga do esquema; aqui só vira texto canônico.
            [padrao], _ = converter_coluna([c.padrao], c.tipo, Fonte(arquivo="*", separador_decimal="ponto"))
            valores = [v or padrao for v in valores]
        prontas[c.nome] = valores

    nomes = [c.nome for c in esquema.colunas]
    nomes += [n for n in prontas if n not in tipos]
    return pd.DataFrame({n: prontas[n] for n in nomes}, index=dados.index, columns=nomes, dtype=object)


def _combinar(
    atuais: list[str], novos: list[str], x: Ligacao, primeira: str, linhas: pd.Index, rel: RelatorioArquivo
) -> None:
    """Duas colunas no mesmo destino: fica o primeiro valor não vazio e o divergente é relatado."""
    rel.avisos.append(f'As colunas "{primeira}" e "{x.origem}" vão para "{x.destino}".')
    for i, novo in enumerate(novos):
        if novo == "" or novo == atuais[i]:
            continue
        if atuais[i] == "":
            atuais[i] = novo
        else:
            rel.valores_descartados.registrar(
                int(linhas[i]), x.origem, f'diverge de "{primeira}", que foi mantida em "{x.destino}"'
            )
