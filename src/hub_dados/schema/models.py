"""Modelo do esquema de padronização. É a única fonte de verdade sobre as colunas."""

from enum import StrEnum
from fnmatch import fnmatchcase
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from ..text import chave

Nome = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class _Base(BaseModel):
    # extra="forbid": um erro de digitação no YAML vira erro claro, em vez de opção ignorada.
    model_config = ConfigDict(extra="forbid", frozen=True)


class Tipo(StrEnum):
    TEXTO = "texto"
    INTEIRO = "inteiro"
    DECIMAL = "decimal"
    DATA = "data"
    DATA_HORA = "data_hora"
    BOOLEANO = "booleano"


class Coluna(_Base):
    nome: Nome
    tipo: Tipo = Tipo.TEXTO
    obrigatoria: bool = False
    padrao: str = ""
    sinonimos: list[Nome] = []


class Fonte(_Base):
    """Exceções para os arquivos cujo nome combina com `arquivo` (aceita * e ?)."""

    arquivo: Nome
    aba: Nome | None = None
    linha_cabecalho: int | None = Field(default=None, ge=1)
    casamento: Literal["nome", "posicao"] = "nome"
    renomear: dict[Nome, Nome] = {}
    ignorar: list[Nome] = []
    separador_decimal: Literal["auto", "virgula", "ponto"] = "auto"
    ordem_data: Literal["dia_mes", "mes_dia"] = "dia_mes"


class Linhas(_Base):
    ocultas: Literal["descartar", "manter"] = "descartar"
    totais: Literal["descartar", "manter"] = "manter"


class Correcoes(_Base):
    remover_vazias: bool = False
    remover_duplicadas: bool = False
    preencher_vazios: str | None = None


class Esquema(_Base):
    versao: Literal[1] = 1
    nome: Nome
    descricao: str = ""
    colunas_extras: Literal["manter", "descartar", "erro"] = "manter"
    coluna_origem: Nome | None = "Arquivo_Origem"
    linhas: Linhas = Linhas()
    correcoes: Correcoes = Correcoes()
    colunas: list[Coluna] = Field(min_length=1)
    fontes: list[Fonte] = []

    @model_validator(mode="after")
    def _sem_ambiguidade(self) -> "Esquema":
        donos: dict[str, str] = {}
        # Nomes primeiro: assim um sinônimo igual ao nome de outra coluna também é apontado.
        for coluna in self.colunas:
            k = chave(coluna.nome)
            if not k:
                raise ValueError(f'a coluna "{coluna.nome}" precisa ter letras ou números')
            if k in donos:
                raise ValueError(f'a coluna "{coluna.nome}" equivale a "{donos[k]}"')
            donos[k] = coluna.nome
        for coluna in self.colunas:
            for sinonimo in coluna.sinonimos:
                k = chave(sinonimo)
                if not k:
                    raise ValueError(f'o sinônimo "{sinonimo}" precisa ter letras ou números')
                if donos.setdefault(k, coluna.nome) != coluna.nome:
                    raise ValueError(
                        f'o sinônimo "{sinonimo}" serve para "{donos[k]}" e "{coluna.nome}"; '
                        "deixe em uma só ou resolva por arquivo em fontes > renomear"
                    )

        nomes = {c.nome for c in self.colunas}
        if self.coluna_origem and chave(self.coluna_origem) in {chave(n) for n in nomes}:
            raise ValueError(f'coluna_origem "{self.coluna_origem}" repete uma coluna do esquema')
        for fonte in self.fontes:
            for destino in fonte.renomear.values():
                if destino not in nomes:
                    raise ValueError(f'fonte "{fonte.arquivo}": o destino "{destino}" não é uma coluna do esquema')
            repetidas = {chave(o) for o in fonte.renomear} & {chave(o) for o in fonte.ignorar}
            if repetidas:
                raise ValueError(f'fonte "{fonte.arquivo}": há coluna em renomear e em ignorar ao mesmo tempo')
        return self

    def coluna(self, nome: str) -> Coluna:
        return next(c for c in self.colunas if c.nome == nome)

    def fonte_para(self, nome_arquivo: str) -> Fonte:
        """Primeira fonte que combina com o arquivo, ou uma fonte padrão."""
        for fonte in self.fontes:
            if fnmatchcase(nome_arquivo.lower(), fonte.arquivo.lower()):
                return fonte
        return Fonte(arquivo="*")
