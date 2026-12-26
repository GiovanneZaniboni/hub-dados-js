"""Gravação do resultado. O formato vem da extensão do arquivo de saída."""

import os
import tempfile
from collections.abc import Callable
from pathlib import Path

from ..core.pipeline import Resultado
from ..errors import HubError
from .text_formats import gravar_csv, gravar_json, gravar_sql
from .xlsx_writer import gravar_xlsx

ESCRITORES: dict[str, Callable[[Resultado, Path], None]] = {
    ".xlsx": gravar_xlsx,
    ".csv": gravar_csv,
    ".json": gravar_json,
    ".sql": gravar_sql,
}


def gravar_atomico(destino: Path, gravar: Callable[[Path], None]) -> None:
    """Grava em um temporário na mesma pasta e só então troca: uma falha nunca deixa arquivo pela metade."""
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        fd, nome = tempfile.mkstemp(dir=destino.parent, prefix=".hub-", suffix=destino.suffix)
        os.close(fd)
        temporario = Path(nome)
        try:
            gravar(temporario)
            temporario.replace(destino)
        finally:
            temporario.unlink(missing_ok=True)
    except OSError as e:
        raise HubError(f"Não foi possível gravar {destino} (está aberto no Excel?): {e.strerror or e}.") from e


def gravar(resultado: Resultado, destino: str | Path) -> Path:
    destino = Path(destino)
    escritor = ESCRITORES.get(destino.suffix.lower())
    if escritor is None:
        raise HubError(f"Formato de saída não suportado. Use {', '.join(ESCRITORES)}.")
    gravar_atomico(destino, lambda p: escritor(resultado, p))
    return destino


__all__ = ["ESCRITORES", "gravar", "gravar_atomico"]
