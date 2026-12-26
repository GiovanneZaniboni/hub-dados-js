"""Hub Web: API (FastAPI) e interface no navegador, para uso local por uma pessoa."""

from .aplicacao import criar_app
from .execucoes import Automacao

__all__ = ["Automacao", "criar_app"]
