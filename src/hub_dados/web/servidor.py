"""Inicia o servidor local."""

import contextlib
import logging
import socket
import threading
import webbrowser

import uvicorn
from fastapi import FastAPI

from ..errors import HubError

log = logging.getLogger(__name__)

ENDERECO = "127.0.0.1"  # nunca 0.0.0.0: o Hub não tem login


def abrir_porta(porta: int) -> socket.socket:
    """Reserva a porta antes de iniciar, para dar um erro claro se estiver ocupada. Porta 0 = qualquer livre."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind((ENDERECO, porta))
    except OSError as e:
        s.close()
        raise HubError(
            f"A porta {porta} está em uso. O Hub já está aberto? Se não, use --porta com outro número."
        ) from e
    return s


def criar_servidor(app: FastAPI) -> uvicorn.Server:
    return uvicorn.Server(uvicorn.Config(app, log_level="warning", timeout_graceful_shutdown=3))


def servir(app: FastAPI, porta: int, abrir_navegador: bool) -> None:
    s = abrir_porta(porta)
    url = f"http://{ENDERECO}:{s.getsockname()[1]}"
    log.info("Hub de Dados em %s (Ctrl+C para encerrar)", url)
    if abrir_navegador:
        temporizador = threading.Timer(1, webbrowser.open, [url])
        temporizador.daemon = True
        temporizador.start()
    with contextlib.suppress(KeyboardInterrupt):
        criar_servidor(app).run(sockets=[s])
    log.info("Hub encerrado; os arquivos temporários foram apagados.")
