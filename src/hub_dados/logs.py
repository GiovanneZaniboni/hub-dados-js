"""Configuração de logs. Regra: registrar arquivos, colunas e contagens, nunca valores de células."""

import logging
import sys


def configurar_logs(detalhado: bool = False) -> None:
    logger = logging.getLogger("hub_dados")
    logger.setLevel(logging.DEBUG if detalhado else logging.INFO)
    logger.handlers.clear()
    saida = logging.StreamHandler(sys.stderr)
    saida.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S"))
    logger.addHandler(saida)
    logger.propagate = False
