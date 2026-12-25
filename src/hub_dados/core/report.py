"""Relatório da execução. Aponta onde estão os problemas (arquivo, linha, coluna) sem copiar os valores."""

from dataclasses import asdict, dataclass, field

from .matcher import Ligacao

MAX_OCORRENCIAS = 50


@dataclass
class Problemas:
    """Contagem completa e amostra das primeiras ocorrências."""

    total: int = 0
    por_coluna: dict[str, int] = field(default_factory=dict)
    amostra: list[dict] = field(default_factory=list)

    def registrar(self, linha: int, coluna: str, motivo: str) -> None:
        self.total += 1
        self.por_coluna[coluna] = self.por_coluna.get(coluna, 0) + 1
        if len(self.amostra) < MAX_OCORRENCIAS:
            self.amostra.append({"linha": linha, "coluna": coluna, "motivo": motivo})


@dataclass
class RelatorioArquivo:
    arquivo: str
    aba: str | None = None
    erro: str | None = None
    linhas_lidas: int = 0
    linhas_usadas: int = 0
    linhas_ocultas: int = 0
    linhas_de_total: int = 0
    colunas: list[Ligacao] = field(default_factory=list)
    colunas_ausentes: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    valores_invalidos: Problemas = field(default_factory=Problemas)
    valores_descartados: Problemas = field(default_factory=Problemas)


@dataclass
class Relatorio:
    esquema: str
    arquivos: list[RelatorioArquivo] = field(default_factory=list)
    linhas: int = 0
    colunas: int = 0
    vazias_por_coluna: dict[str, int] = field(default_factory=dict)
    linhas_vazias: int = 0
    linhas_repetidas: int = 0
    linhas_vazias_removidas: int = 0
    linhas_repetidas_removidas: int = 0

    @property
    def rejeitados(self) -> list[RelatorioArquivo]:
        return [a for a in self.arquivos if a.erro]

    def como_dict(self) -> dict:
        return asdict(self)
