"""Fluxo principal: ler -> padronizar -> juntar -> corrigir."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from ..errors import HubError, LimiteError
from ..limits import LIMITES, Limites
from ..readers import OpcoesLeitura, ler_arquivo
from ..schema.models import Esquema, Tipo
from .fixes import corrigir
from .merge import juntar
from .report import Relatorio, RelatorioArquivo
from .standardize import padronizar

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Entrada:
    """Um arquivo, ou uma aba específica dele. `nome` é o nome mostrado e usado para achar a fonte no esquema."""

    caminho: Path
    nome: str
    aba: str | None = None

    @property
    def rotulo(self) -> str:
        return f"{self.nome} ({self.aba})" if self.aba else self.nome

    def opcoes(self, esquema: Esquema) -> OpcoesLeitura:
        fonte = esquema.fonte_para(self.nome)
        if self.aba is None or self.aba == fonte.aba:
            return OpcoesLeitura(fonte.aba, fonte.linha_cabecalho)
        # A linha de cabeçalho do esquema vale para a aba que ele cita, não para outra escolhida à mão.
        return OpcoesLeitura(self.aba, None if fonte.aba else fonte.linha_cabecalho)


@dataclass
class Resultado:
    """`dados` só tem textos canônicos; `tipos` diz como cada coluna do esquema deve ser interpretada."""

    dados: pd.DataFrame
    tipos: dict[str, Tipo]
    relatorio: Relatorio


def unificar(arquivos: Sequence[str | Path | Entrada], esquema: Esquema, limites: Limites = LIMITES) -> Resultado:
    """
    Unifica os arquivos (ou abas, com `Entrada`). Um arquivo com problema não interrompe os demais: fica em
    `relatorio.rejeitados`, e quem chama decide se aceita um resultado parcial.
    """
    if not arquivos:
        raise HubError("Nenhum arquivo para unificar.")
    if len(arquivos) > limites.max_arquivos:
        raise LimiteError(f"Máximo de {limites.max_arquivos} arquivos por vez.")

    relatorio = Relatorio(esquema=esquema.nome)
    tabelas: list[tuple[str, pd.DataFrame]] = []
    total = 0
    for item in arquivos:
        entrada = item if isinstance(item, Entrada) else Entrada(Path(item), Path(item).name)
        rel = RelatorioArquivo(arquivo=entrada.rotulo, aba=entrada.aba)
        relatorio.arquivos.append(rel)
        try:
            tabela = ler_arquivo(entrada.caminho, entrada.opcoes(esquema), limites)
            df = padronizar(tabela, esquema, esquema.fonte_para(entrada.nome), rel)
        except HubError as e:
            rel.erro = str(e)
            log.error("%s: rejeitado. %s", entrada.rotulo, e)
            continue
        total += len(df)
        if total > limites.max_linhas_total:
            raise LimiteError(f"O total de linhas excede o limite de {limites.max_linhas_total}.")
        tabelas.append((entrada.rotulo, df))
        _registrar(rel)

    dados, origem = juntar(tabelas, esquema)
    dados = corrigir(dados, esquema, origem, relatorio)
    return Resultado(dados, {c.nome: c.tipo for c in esquema.colunas}, relatorio)


def _registrar(rel: RelatorioArquivo) -> None:
    log.info("%s: %d linha(s) usada(s) de %d.", rel.arquivo, rel.linhas_usadas, rel.linhas_lidas)
    for aviso in rel.avisos:
        log.warning("%s: %s", rel.arquivo, aviso)
    if rel.linhas_ocultas:
        log.warning("%s: %d linha(s) oculta(s) por filtro.", rel.arquivo, rel.linhas_ocultas)
    if rel.linhas_de_total:
        log.warning("%s: %d linha(s) que parece(m) total.", rel.arquivo, rel.linhas_de_total)
    if rel.valores_invalidos.total:
        log.warning(
            "%s: %d valor(es) não convertido(s), mantidos como no original: %s.",
            rel.arquivo,
            rel.valores_invalidos.total,
            _contagem(rel.valores_invalidos.por_coluna),
        )
    if rel.valores_descartados.total:
        log.warning(
            "%s: %d valor(es) divergente(s) descartado(s): %s.",
            rel.arquivo,
            rel.valores_descartados.total,
            _contagem(rel.valores_descartados.por_coluna),
        )
    if rel.colunas_ausentes:
        log.info("%s: sem as colunas %s.", rel.arquivo, ", ".join(rel.colunas_ausentes))


def _contagem(por_coluna: dict[str, int]) -> str:
    return ", ".join(f"{c} ({n})" for c, n in por_coluna.items())
