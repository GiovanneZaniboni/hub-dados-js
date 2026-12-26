"""Executa automações registradas em um processo separado, uma por vez, guardando status e log."""

import contextlib
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from importlib.util import find_spec
from pathlib import Path
from uuid import uuid4

from ..errors import HubError
from ..readers import EXTENSOES

MAX_LINHAS_LOG = 2_000
MAX_EXECUCOES = 20


@dataclass(frozen=True)
class Automacao:
    """
    Automação que o Hub pode executar com `python -m <modulo>`. O que ela gravar na pasta da variável
    HUB_PASTA_SAIDA aparece no Hub; se `gera_planilhas`, pode ser enviado direto para a unificação.
    """

    id: str
    nome: str
    descricao: str
    modulo: str
    tipo: str = "coleta"  # coleta | teste
    gera_planilhas: bool = False
    tempo_maximo_s: int = 600


@dataclass
class _Execucao:
    id: str
    automacao: Automacao
    pasta: tempfile.TemporaryDirectory
    processo: subprocess.Popen
    inicio: float = field(default_factory=time.time)
    fim: float | None = None
    status: str = "executando"  # executando | sucesso | falha | cancelada
    log: deque[str] = field(default_factory=lambda: deque(maxlen=MAX_LINHAS_LOG))

    def planilhas(self) -> list[Path]:
        if self.status != "sucesso" or not self.automacao.gera_planilhas:
            return []
        return sorted(p for p in Path(self.pasta.name).iterdir() if p.is_file() and p.suffix.lower() in EXTENSOES)

    def como_dict(self) -> dict:
        return {
            "id": self.id,
            "automacao": self.automacao.id,
            "status": self.status,
            "inicio": self.inicio,
            "duracao_s": round((self.fim or time.time()) - self.inicio, 1),
            "log": list(self.log),
            "planilhas": [p.name for p in self.planilhas()],
        }


def _encerrar_processo(processo: subprocess.Popen) -> None:
    """Encerra o processo e os filhos: matar só o Python deixaria o navegador aberto."""
    if processo.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(processo.pid)], capture_output=True, check=False)
    else:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(processo.pid, signal.SIGKILL)  # o processo é líder do grupo (start_new_session)


class Execucoes:
    def __init__(self, automacoes: Sequence[Automacao], raiz: Path) -> None:
        self._automacoes = {a.id: a for a in automacoes}
        self._raiz = raiz
        self._execucoes: dict[str, _Execucao] = {}
        self._trava = threading.Lock()

    def automacoes(self) -> list[dict]:
        instalado = find_spec("playwright") is not None
        with self._trava:
            ultimas = {e.automacao.id: e.id for e in self._execucoes.values()}
        return [
            {
                "id": a.id,
                "nome": a.nome,
                "descricao": a.descricao,
                "tipo": a.tipo,
                "disponivel": instalado,
                "ultima_execucao": ultimas.get(a.id),
            }
            for a in self._automacoes.values()
        ]

    def iniciar(self, automacao_id: str) -> dict:
        automacao = self._automacoes.get(automacao_id)
        if automacao is None:
            raise HubError("Automação desconhecida.")
        with self._trava:
            if any(e.status == "executando" for e in self._execucoes.values()):
                raise HubError("Já há uma automação em execução. Espere terminar ou cancele.")
            while len(self._execucoes) >= MAX_EXECUCOES:
                antiga = self._execucoes.pop(next(iter(self._execucoes)))
                antiga.pasta.cleanup()
            pasta = tempfile.TemporaryDirectory(prefix="hub-automacao-", ignore_cleanup_errors=True)
            # Os temporários da automação ficam na mesma pasta: se ela for interrompida, somem junto.
            temporarios = str(Path(pasta.name) / "t")
            os.mkdir(temporarios)
            ambiente = {
                **os.environ,
                **dict.fromkeys(("TMPDIR", "TEMP", "TMP"), temporarios),
                "HUB_PASTA_SAIDA": pasta.name,
                "PYTHONIOENCODING": "utf-8",
            }
            try:
                processo = subprocess.Popen(
                    [sys.executable, "-u", "-m", automacao.modulo],
                    cwd=self._raiz,
                    env=ambiente,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    start_new_session=True,
                )
            except OSError as e:
                pasta.cleanup()
                raise HubError("Não foi possível iniciar a automação.") from e
            execucao = _Execucao(uuid4().hex, automacao, pasta, processo)
            self._execucoes[execucao.id] = execucao
        threading.Thread(target=self._acompanhar, args=(execucao,), daemon=True).start()
        return execucao.como_dict()

    def _acompanhar(self, e: _Execucao) -> None:
        def estourou() -> None:
            e.log.append(f"Tempo máximo de {e.automacao.tempo_maximo_s} s atingido; execução encerrada.")
            _encerrar_processo(e.processo)

        limite = threading.Timer(e.automacao.tempo_maximo_s, estourou)
        limite.daemon = True
        limite.start()
        try:
            for linha in e.processo.stdout:
                e.log.append(linha.rstrip("\n")[:2000])
            codigo = e.processo.wait()
        finally:
            limite.cancel()
        with self._trava:
            e.fim = time.time()
            if e.status == "executando":
                e.status = "sucesso" if codigo == 0 else "falha"

    def _obter(self, id_: str) -> _Execucao:
        with self._trava:
            execucao = self._execucoes.get(id_)
        if execucao is None:
            raise HubError("Execução não encontrada.")
        return execucao

    def consultar(self, id_: str) -> dict:
        return self._obter(id_).como_dict()

    def planilhas(self, id_: str) -> list[Path]:
        return self._obter(id_).planilhas()

    def cancelar(self, id_: str) -> dict:
        e = self._obter(id_)
        with self._trava:
            if e.status != "executando":
                return e.como_dict()
            e.status, e.fim = "cancelada", time.time()
            e.log.append("Cancelada.")
        _encerrar_processo(e.processo)
        return e.como_dict()

    def encerrar(self) -> None:
        for e in list(self._execucoes.values()):
            _encerrar_processo(e.processo)
            e.pasta.cleanup()
        self._execucoes.clear()
