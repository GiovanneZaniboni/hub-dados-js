"""Hub de Dados: unifica planilhas com colunas padronizadas por um esquema YAML."""

from .core.pipeline import Resultado, unificar
from .errors import HubError
from .schema import Esquema, carregar_esquema

__version__ = "2.0.0"
__all__ = ["Esquema", "HubError", "Resultado", "carregar_esquema", "unificar"]
