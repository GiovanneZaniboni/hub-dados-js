"""Abre o Hub de Dados no navegador:  python app.py  (aceita --porta e --sem-navegador)."""

import os
import sys
from pathlib import Path

try:
    from hub_dados.cli import main
except ModuleNotFoundError as e:
    sys.exit(f"Falta instalar as dependências ({e.name}). Rode nesta pasta:  pip install -e .")

if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    raise SystemExit(main(["web", *sys.argv[1:]]))
