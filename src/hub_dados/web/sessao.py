"""Estado do Hub Web: arquivos enviados e último resultado, em uma pasta temporária apagada ao limpar ou sair."""

import json
import re
import shutil
import tempfile
import threading
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from ..core.pipeline import Entrada, Resultado, unificar
from ..errors import HubError, LimiteError
from ..limits import LIMITES, Limites
from ..readers import OpcoesLeitura, ler_arquivo, listar_abas
from ..schema import Esquema
from ..writers import ESCRITORES, gravar

RELATORIO = "relatorio"
FORMATOS = (*(ext.lstrip(".") for ext in ESCRITORES), RELATORIO)
LINHAS_PREVIA = 200


@dataclass
class ArquivoEnviado:
    id: str
    nome: str
    caminho: Path
    bytes: int
    abas: list[dict] = field(default_factory=list)  # {nome, linhas, erro, padrao}

    def como_dict(self) -> dict:
        return {"id": self.id, "nome": self.nome, "bytes": self.bytes, "abas": self.abas}


def _nome_seguro(nome: str) -> str:
    """Só o nome, sem pastas nem caracteres de controle. O arquivo em disco usa outro nome, gerado aqui."""
    return re.sub(r"[\x00-\x1f\x7f]", "", nome.replace("\\", "/").rsplit("/", 1)[-1]).strip()[:200] or "arquivo"


class Sessao:
    """Uma trava única basta: o Hub atende uma pessoa, e assim limpar nunca apaga um arquivo em uso."""

    def __init__(self, limites: Limites = LIMITES) -> None:
        self.limites = limites
        self._trava = threading.RLock()
        self._pasta: tempfile.TemporaryDirectory | None = None
        self._arquivos: dict[str, ArquivoEnviado] = {}
        self._resultado: Resultado | None = None

    @property
    def pasta(self) -> Path:
        if self._pasta is None:
            self._pasta = tempfile.TemporaryDirectory(prefix="hub-dados-", ignore_cleanup_errors=True)
        return Path(self._pasta.name)

    def listar(self) -> list[dict]:
        with self._trava:
            return [a.como_dict() for a in self._arquivos.values()]

    def adicionar(self, nome: str, origem: BinaryIO) -> dict:
        nome = _nome_seguro(nome)
        with self._trava:
            if len(self._arquivos) >= self.limites.max_arquivos:
                raise LimiteError(f"Máximo de {self.limites.max_arquivos} arquivos por vez.")
            id_ = uuid4().hex
            destino = self.pasta / f"{id_}{Path(nome).suffix.lower()}"
            try:
                tamanho = self._copiar(origem, destino)
                arquivo = ArquivoEnviado(id_, self._nome_livre(nome), destino, tamanho)
                arquivo.abas = self._examinar(destino)
            except BaseException:
                destino.unlink(missing_ok=True)
                raise
            self._arquivos[id_] = arquivo
            return arquivo.como_dict()

    def _copiar(self, origem: BinaryIO, destino: Path) -> int:
        total = 0
        with destino.open("wb") as saida:
            while bloco := origem.read(1 << 20):
                total += len(bloco)
                if total > self.limites.max_bytes_arquivo:
                    raise LimiteError(f"O arquivo excede o limite de {self.limites.max_bytes_arquivo // 1024**2} MB.")
                saida.write(bloco)
        return total

    def _nome_livre(self, nome: str) -> str:
        """Nomes repetidos ganham "(2)": a coluna de origem precisa distinguir os arquivos."""
        usados = {a.nome.lower() for a in self._arquivos.values()}
        base, sufixo, n, livre = Path(nome).stem, Path(nome).suffix, 2, nome
        while livre.lower() in usados:
            livre, n = f"{base} ({n}){sufixo}", n + 1
        return livre

    def _examinar(self, caminho: Path) -> list[dict]:
        """Lê cada aba para contar as linhas. Uma aba ilegível não impede o uso das outras."""
        nomes, padrao = listar_abas(caminho, self.limites)
        if not nomes:
            linhas = len(ler_arquivo(caminho, limites=self.limites).dados)
            return [{"nome": None, "linhas": linhas, "erro": None, "padrao": True}]
        abas = []
        for nome in nomes:
            aba = {"nome": nome, "linhas": 0, "erro": None, "padrao": nome == padrao}
            try:
                aba["linhas"] = len(ler_arquivo(caminho, OpcoesLeitura(aba=nome), self.limites).dados)
            except HubError as e:
                aba["erro"] = str(e)
            abas.append(aba)
        if all(a["erro"] for a in abas):
            raise HubError(next(a["erro"] for a in abas if a["padrao"]))
        return abas

    def abas_do_esquema(self, esquema: Esquema) -> dict[str, str]:
        with self._trava:
            return {a.id: aba for a in self._arquivos.values() if (aba := esquema.fonte_para(a.nome).aba)}

    def remover(self, id_: str) -> bool:
        with self._trava:
            arquivo = self._arquivos.pop(id_, None)
            if arquivo:
                arquivo.caminho.unlink(missing_ok=True)
            return arquivo is not None

    def limpar(self) -> None:
        with self._trava:
            self._arquivos.clear()
            self._resultado = None
            if self._pasta:
                self._pasta.cleanup()
                self._pasta = None

    def unificar(self, selecao: Sequence[tuple[str, Sequence[str]]], esquema: Esquema) -> Resultado:
        """`selecao`: (id do arquivo, abas escolhidas). Sem abas, usa a do esquema ou a maior."""
        with self._trava:
            self._descartar_resultado()
            entradas = []
            for id_, abas in selecao:
                arquivo = self._arquivos.get(id_)
                if arquivo is None:
                    raise HubError("Um dos arquivos não está mais no Hub. Envie-o de novo.")
                entradas += [Entrada(arquivo.caminho, arquivo.nome, aba) for aba in (abas or [None])]
            self._resultado = unificar(entradas, esquema, self.limites)
            return self._resultado

    def _descartar_resultado(self) -> None:
        self._resultado = None
        if self._pasta:
            shutil.rmtree(self.pasta / "saida", ignore_errors=True)

    def exportar(self, formato: str) -> tuple[Path, str]:
        """Gera o arquivo na primeira vez que é pedido. Devolve (caminho, nome para download)."""
        with self._trava:
            if self._resultado is None:
                raise HubError("Ainda não há resultado. Unifique os arquivos primeiro.")
            nome = "dados_unificados.relatorio.json" if formato == RELATORIO else f"dados_unificados.{formato}"
            destino = self.pasta / "saida" / nome
            if not destino.exists():
                if formato == RELATORIO:
                    destino.parent.mkdir(exist_ok=True)
                    texto = json.dumps(self._resultado.relatorio.como_dict(), ensure_ascii=False, indent=2)
                    destino.write_text(texto, encoding="utf-8")
                elif len(self._resultado.relatorio.rejeitados) == len(self._resultado.relatorio.arquivos):
                    raise HubError("Nenhum arquivo pôde ser usado; não há dados para baixar.")
                else:
                    gravar(self._resultado, destino)
            return destino, nome


def previa(resultado: Resultado) -> dict:
    dados = resultado.dados
    return {
        "colunas": [{"nome": c, "tipo": t.value if (t := resultado.tipos.get(c)) else None} for c in dados.columns],
        "linhas": dados.head(LINHAS_PREVIA).values.tolist(),
    }
