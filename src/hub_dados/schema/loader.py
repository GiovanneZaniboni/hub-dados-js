"""Leitura e validação do arquivo YAML do esquema."""

from pathlib import Path

import yaml
from pydantic import ValidationError

from ..errors import EsquemaError
from .models import Esquema, Tipo

PASTA_ESQUEMAS = Path("config/schemas")


class _LeitorYaml(yaml.SafeLoader):
    """SafeLoader que recusa chaves repetidas (o PyYAML ficaria com a última, em silêncio)."""


def _mapa_sem_repeticao(loader: _LeitorYaml, node: yaml.MappingNode, deep: bool = False) -> dict:
    vistas = set()
    for no_chave, _ in node.value:
        k = loader.construct_object(no_chave, deep=True)
        if k in vistas:
            raise yaml.constructor.ConstructorError(None, None, f'chave repetida: "{k}"', no_chave.start_mark)
        vistas.add(k)
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


_LeitorYaml.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    lambda loader, node: _mapa_sem_repeticao(loader, node, deep=True),
)


def localizar_esquema(nome_ou_caminho: str) -> Path:
    """Aceita um caminho ("x/y.yaml") ou só o nome de um esquema em config/schemas."""
    candidatos = [
        Path(nome_ou_caminho),
        PASTA_ESQUEMAS / f"{nome_ou_caminho}.yaml",
        PASTA_ESQUEMAS / f"{nome_ou_caminho}.yml",
    ]
    for caminho in candidatos:
        if caminho.is_file():
            return caminho
    raise EsquemaError(f'Esquema "{nome_ou_caminho}" não encontrado (nem em {PASTA_ESQUEMAS}/).')


def listar_esquemas(pasta: Path = PASTA_ESQUEMAS) -> dict[str, Path]:
    """Nome (sem extensão) -> caminho dos esquemas da pasta."""
    if not pasta.is_dir():
        return {}
    return {p.stem: p for p in sorted(pasta.iterdir()) if p.suffix in (".yaml", ".yml") and p.is_file()}


def carregar_esquema(caminho: str | Path) -> Esquema:
    caminho = Path(caminho)
    try:
        texto = caminho.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as e:
        raise EsquemaError(f"Não foi possível ler o esquema {caminho}: {e}") from e
    return interpretar_esquema(texto, str(caminho))


def interpretar_esquema(texto: str, origem: str) -> Esquema:
    try:
        dados = yaml.load(texto, Loader=_LeitorYaml)
    except yaml.YAMLError as e:
        raise EsquemaError(f"YAML inválido em {origem}: {e}") from e
    if not isinstance(dados, dict):
        raise EsquemaError(f"O esquema {origem} está vazio ou não é um mapa de opções.")
    return validar_esquema(dados, origem)


def validar_esquema(dados: dict, origem: str) -> Esquema:
    from ..core.convert import Conversor  # import tardio: convert depende de schema.models

    try:
        esquema = Esquema.model_validate(dados)
    except ValidationError as e:
        linhas = [f"  - {' > '.join(map(str, x['loc'])) or 'esquema'}: {x['msg']}" for x in e.errors()]
        raise EsquemaError(f"Esquema inválido em {origem}:\n" + "\n".join(linhas)) from e

    for coluna in esquema.colunas:
        if coluna.padrao and coluna.tipo is not Tipo.TEXTO:
            _, problema = Conversor(coluna.tipo, "ponto", "dia_mes").converter(coluna.padrao)
            if problema:
                raise EsquemaError(
                    f'Esquema inválido em {origem}: o padrão da coluna "{coluna.nome}" não é {coluna.tipo.value}.'
                )
    return esquema
