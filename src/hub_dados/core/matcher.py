"""Liga cada coluna de um arquivo a uma coluna do esquema."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from ..errors import PadronizacaoError
from ..schema.models import Esquema, Fonte
from ..text import chave

Como = Literal["renomeada", "posicao", "nome", "sinonimo", "extra", "descartada", "ignorada"]


@dataclass(frozen=True)
class Ligacao:
    origem: str
    destino: str | None  # None = a coluna não vai para o resultado
    como: Como


def chave_extra(nome: str) -> str:
    """Chave de comparação de colunas fora do esquema (nomes só com símbolos não podem virar "")."""
    return chave(nome) or nome.casefold()


def ligar_colunas(colunas: Sequence[str], esquema: Esquema, fonte: Fonte) -> tuple[list[Ligacao], list[str]]:
    """Prioridade: ignorar > renomear > posição > nome > sinônimo > extra. Devolve ligações e avisos."""
    por_nome = {chave(c.nome): c.nome for c in esquema.colunas}
    por_sinonimo = {chave(s): c.nome for c in esquema.colunas for s in c.sinonimos}
    renomear = {chave_extra(o): d for o, d in fonte.renomear.items()}
    ignorar = {chave_extra(o) for o in fonte.ignorar}

    ligacoes: list[Ligacao] = []
    extras: list[str] = []
    for i, origem in enumerate(colunas):
        k = chave_extra(origem)
        if k in ignorar:
            ligacoes.append(Ligacao(origem, None, "ignorada"))
        elif k in renomear:
            ligacoes.append(Ligacao(origem, renomear[k], "renomeada"))
        elif fonte.casamento == "posicao" and i < len(esquema.colunas):
            ligacoes.append(Ligacao(origem, esquema.colunas[i].nome, "posicao"))
        elif k in por_nome:
            ligacoes.append(Ligacao(origem, por_nome[k], "nome"))
        elif k in por_sinonimo:
            ligacoes.append(Ligacao(origem, por_sinonimo[k], "sinonimo"))
        elif esquema.colunas_extras == "descartar":
            ligacoes.append(Ligacao(origem, None, "descartada"))
        else:
            extras.append(origem)
            ligacoes.append(Ligacao(origem, origem, "extra"))

    if extras and esquema.colunas_extras == "erro":
        raise PadronizacaoError(f"Colunas fora do esquema: {', '.join(extras)}.")

    presentes = {chave_extra(c) for c in colunas}
    avisos = [
        f'A coluna "{o}", citada no esquema para este arquivo, não existe nele.'
        for o in [*fonte.renomear, *fonte.ignorar]
        if chave_extra(o) not in presentes
    ]
    if all(x.destino is None or x.como == "extra" for x in ligacoes):
        avisos.append("Nenhuma coluna foi reconhecida pelo esquema.")
    return ligacoes, avisos
