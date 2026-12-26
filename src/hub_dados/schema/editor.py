"""Edição de sinônimos: em memória (só para uma execução) ou no YAML, preservando comentários."""

import io
from collections.abc import Mapping, Sequence
from pathlib import Path

import yaml as pyyaml
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedSeq
from ruamel.yaml.scalarstring import DoubleQuotedScalarString

from ..errors import EsquemaError
from .loader import carregar_esquema, interpretar_esquema, validar_esquema
from .models import Esquema


def _conferir_colunas(esquema: Esquema, sinonimos: Mapping[str, Sequence[str]]) -> None:
    desconhecidas = set(sinonimos) - {c.nome for c in esquema.colunas}
    if desconhecidas:
        raise EsquemaError(f"Colunas que não existem no esquema: {', '.join(sorted(desconhecidas))}.")


def com_sinonimos(esquema: Esquema, sinonimos: Mapping[str, Sequence[str]]) -> Esquema:
    """Cópia validada do esquema com os sinônimos trocados nas colunas citadas."""
    _conferir_colunas(esquema, sinonimos)
    dados = esquema.model_dump()
    for coluna in dados["colunas"]:
        if coluna["nome"] in sinonimos:
            coluna["sinonimos"] = list(sinonimos[coluna["nome"]])
    return validar_esquema(dados, esquema.nome)


def _com_aspas(valor: str) -> str:
    """O leitor (YAML 1.1) entende `no`, `on`, datas etc. de outro jeito que o escritor (1.2): força aspas."""
    try:
        seguro = pyyaml.safe_load(valor) == valor
    except pyyaml.YAMLError:
        seguro = False
    return valor if seguro else DoubleQuotedScalarString(valor)


def salvar_sinonimos(caminho: Path, sinonimos: Mapping[str, Sequence[str]]) -> Esquema:
    """Troca só os sinônimos citados no arquivo YAML; o resto, comentários inclusive, fica como está."""
    from ..writers import gravar_atomico  # import tardio: writers depende de core, que depende de schema

    novo = com_sinonimos(carregar_esquema(caminho), sinonimos)
    yaml = YAML()
    yaml.preserve_quotes = True
    yaml.width = 4096
    yaml.indent(mapping=2, sequence=4, offset=2)
    yaml.representer.add_representer(type(None), lambda r, _: r.represent_scalar("tag:yaml.org,2002:null", "null"))
    documento = yaml.load(caminho.read_text(encoding="utf-8-sig"))
    finais = {c.nome: c.sinonimos for c in novo.colunas}
    for coluna in documento["colunas"]:
        nome = str(coluna["nome"]).strip()
        if nome not in sinonimos or list(coluna.get("sinonimos") or []) == finais[nome]:
            continue
        lista = CommentedSeq(_com_aspas(v) for v in finais[nome])
        lista.fa.set_flow_style()
        coluna["sinonimos"] = lista

    saida = io.StringIO()
    yaml.dump(documento, saida)
    if interpretar_esquema(saida.getvalue(), str(caminho)) != novo:
        raise EsquemaError("Não foi possível salvar o esquema sem alterar outras opções; edite o arquivo YAML.")
    gravar_atomico(caminho, lambda p: p.write_text(saida.getvalue(), encoding="utf-8"))
    return novo
