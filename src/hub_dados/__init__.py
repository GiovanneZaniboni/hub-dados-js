"""Hub de Dados: unifica planilhas com colunas padronizadas por um esquema YAML."""

from .core.pipeline import Entrada, Resultado, unificar
from .errors import HubError
from .schema import Esquema, carregar_esquema

__version__ = "2.0.0"
__all__ = ["Entrada", "Esquema", "HubError", "Resultado", "carregar_esquema", "unificar"]
