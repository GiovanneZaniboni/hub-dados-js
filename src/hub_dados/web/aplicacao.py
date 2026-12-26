"""Rotas da API e entrega da interface."""

import logging
import mimetypes
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, StringConstraints
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ..errors import EsquemaError, HubError
from ..limits import LIMITES, Limites
from ..schema import Esquema, carregar_esquema, listar_esquemas, validar_esquema
from ..schema.editor import com_sinonimos, salvar_sinonimos
from ..schema.loader import PASTA_ESQUEMAS
from .execucoes import Automacao, Execucoes
from .sessao import FORMATOS, Sessao, previa

log = logging.getLogger(__name__)

PASTA_ESTATICA = Path(__file__).parent / "static"
CABECALHOS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; font-src data:; img-src data:; "
        "connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'; "
        "require-trusted-types-for 'script'; trusted-types 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cache-Control": "no-store",
}

Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Sinonimos = dict[Texto, list[Texto]]


class _Pedido(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PedidoSinonimos(_Pedido):
    sinonimos: Sinonimos


class ArquivoEscolhido(_Pedido):
    id: str
    abas: list[str] = []


class Regras(_Pedido):
    """O mesmo que `linhas`, `correcoes` e `colunas_extras` do YAML, só para esta execução."""

    ocultas: Literal["descartar", "manter"]
    totais: Literal["descartar", "manter"]
    remover_vazias: bool
    remover_duplicadas: bool
    preencher_vazios: str | None = None
    colunas_extras: Literal["manter", "descartar", "erro"]


class PedidoUnificar(_Pedido):
    esquema: str
    arquivos: list[ArquivoEscolhido]
    sinonimos: Sinonimos = {}
    regras: Regras | None = None


def _regras_do_esquema(e: Esquema) -> Regras:
    return Regras(**e.linhas.model_dump(), **e.correcoes.model_dump(), colunas_extras=e.colunas_extras)


def _com_regras(e: Esquema, r: Regras) -> Esquema:
    dados = e.model_dump()
    dados["linhas"] = {"ocultas": r.ocultas, "totais": r.totais}
    dados["correcoes"] = {
        "remover_vazias": r.remover_vazias,
        "remover_duplicadas": r.remover_duplicadas,
        "preencher_vazios": r.preencher_vazios or None,
    }
    dados["colunas_extras"] = r.colunas_extras
    return validar_esquema(dados, e.nome)


def _descrever(nome: str, e: Esquema) -> dict:
    return {
        "nome": nome,
        "descricao": e.descricao,
        "coluna_origem": e.coluna_origem,
        "colunas": [
            {"nome": c.nome, "tipo": c.tipo.value, "obrigatoria": c.obrigatoria, "sinonimos": c.sinonimos}
            for c in e.colunas
        ],
        "regras": _regras_do_esquema(e).model_dump(),
    }


def criar_app(
    automacoes: Sequence[Automacao] = (),
    raiz: Path | None = None,
    pasta_esquemas: Path | None = None,
    limites: Limites = LIMITES,
) -> FastAPI:
    raiz = raiz or Path.cwd()
    pasta_esquemas = pasta_esquemas or raiz / PASTA_ESQUEMAS
    sessao = Sessao(limites)
    execucoes = Execucoes(automacoes, raiz)

    @asynccontextmanager
    async def ciclo_de_vida(_: FastAPI) -> AsyncIterator[None]:
        yield
        execucoes.encerrar()
        sessao.limpar()

    app = FastAPI(title="Hub de Dados", lifespan=ciclo_de_vida, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def proteger(request: Request, seguir):
        # Um site aberto em outra aba não consegue mandar este cabeçalho sem CORS, que não é liberado.
        if request.method not in ("GET", "HEAD") and request.headers.get("x-hub-dados") != "1":
            resposta = JSONResponse({"erro": "Pedido recusado: não veio da interface do Hub."}, 403)
        else:
            try:
                resposta = await seguir(request)
            except Exception as e:
                # Só o tipo, na tela e no log: a mensagem pode conter dados da planilha.
                log.error("Erro inesperado (%s) em %s.", type(e).__name__, request.url.path)
                resposta = JSONResponse({"erro": f"Erro inesperado ({type(e).__name__})."}, 500)
        resposta.headers.update(CABECALHOS)
        return resposta

    # Recusa outros nomes de host (DNS rebinding): só o próprio computador usa o Hub.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.exception_handler(HubError)
    async def erro_previsto(_: Request, e: HubError) -> JSONResponse:
        return JSONResponse({"erro": str(e)}, 400)

    @app.exception_handler(HTTPException)
    async def erro_http(_: Request, e: HTTPException) -> JSONResponse:
        return JSONResponse({"erro": "Não encontrado." if e.status_code == 404 else str(e.detail)}, e.status_code)

    @app.exception_handler(RequestValidationError)
    async def pedido_invalido(_: Request, e: RequestValidationError) -> JSONResponse:
        campos = ", ".join(sorted({str(x["loc"][-1]) for x in e.errors()}))
        return JSONResponse({"erro": f"Pedido inválido ({campos})."}, 422)

    def caminho_do_esquema(nome: str) -> Path:
        # Só nomes que existem na pasta: nenhum caminho vindo do navegador é aberto.
        caminho = listar_esquemas(pasta_esquemas).get(nome)
        if caminho is None:
            raise EsquemaError(f'Esquema "{nome}" não encontrado.')
        return caminho

    # As funções abaixo são síncronas de propósito: o FastAPI as roda fora do laço de eventos.

    # ---- arquivos ----

    @app.get("/api/arquivos")
    def arquivos() -> dict:
        return {"arquivos": sessao.listar()}

    @app.get("/api/abas")
    def abas(esquema: str) -> dict:
        """Aba que o esquema manda usar em cada arquivo enviado, para a tela já vir marcada certa."""
        return {"abas": sessao.abas_do_esquema(carregar_esquema(caminho_do_esquema(esquema)))}

    @app.post("/api/arquivos")
    def enviar(arquivos: Annotated[list[UploadFile], File()]) -> dict:
        aceitos, recusados = [], []
        for arquivo in arquivos:
            try:
                aceitos.append(sessao.adicionar(arquivo.filename or "", arquivo.file))
            except HubError as e:
                recusados.append({"nome": arquivo.filename, "erro": str(e)})
        return {"arquivos": aceitos, "recusados": recusados}

    @app.delete("/api/arquivos/{id_}")
    def remover(id_: str) -> dict:
        return {"removido": sessao.remover(id_)}

    @app.delete("/api/sessao")
    def limpar() -> dict:
        sessao.limpar()
        return {"limpo": True}

    # ---- esquemas ----

    @app.get("/api/esquemas")
    def esquemas() -> dict:
        lista = []
        for nome, caminho in listar_esquemas(pasta_esquemas).items():
            try:
                lista.append({"nome": nome, "descricao": carregar_esquema(caminho).descricao, "erro": None})
            except EsquemaError as e:
                lista.append({"nome": nome, "descricao": "", "erro": str(e)})
        return {"esquemas": lista}

    @app.get("/api/esquemas/{nome}")
    def esquema(nome: str) -> dict:
        return _descrever(nome, carregar_esquema(caminho_do_esquema(nome)))

    @app.post("/api/esquemas/{nome}/validar")
    def validar(nome: str, pedido: PedidoSinonimos) -> dict:
        return _descrever(nome, com_sinonimos(carregar_esquema(caminho_do_esquema(nome)), pedido.sinonimos))

    @app.put("/api/esquemas/{nome}/sinonimos")
    def salvar(nome: str, pedido: PedidoSinonimos) -> dict:
        return _descrever(nome, salvar_sinonimos(caminho_do_esquema(nome), pedido.sinonimos))

    # ---- unificação ----

    @app.post("/api/unificar")
    def unificar(pedido: PedidoUnificar) -> dict:
        e = com_sinonimos(carregar_esquema(caminho_do_esquema(pedido.esquema)), pedido.sinonimos)
        if pedido.regras:
            e = _com_regras(e, pedido.regras)
        resultado = sessao.unificar([(a.id, a.abas) for a in pedido.arquivos], e)
        return {
            "relatorio": resultado.relatorio.como_dict(),
            "previa": previa(resultado),
            "regras": _regras_do_esquema(e).model_dump(),
        }

    @app.get("/api/resultado/{formato}")
    def baixar(formato: str) -> FileResponse:
        if formato not in FORMATOS:
            raise HubError(f"Formato não suportado. Use {', '.join(FORMATOS)}.")
        caminho, nome = sessao.exportar(formato)
        return FileResponse(caminho, filename=nome, media_type="application/octet-stream")

    # ---- automações ----

    @app.get("/api/automacoes")
    def listar_automacoes() -> dict:
        return {"automacoes": execucoes.automacoes()}

    @app.post("/api/automacoes/{id_}/executar")
    def executar(id_: str) -> dict:
        return execucoes.iniciar(id_)

    @app.get("/api/execucoes/{id_}")
    def execucao(id_: str) -> dict:
        return execucoes.consultar(id_)

    @app.post("/api/execucoes/{id_}/cancelar")
    def cancelar(id_: str) -> dict:
        return execucoes.cancelar(id_)

    @app.post("/api/execucoes/{id_}/usar")
    def usar_planilhas(id_: str) -> dict:
        aceitos, recusados = [], []
        for caminho in execucoes.planilhas(id_):
            try:
                with caminho.open("rb") as f:
                    aceitos.append(sessao.adicionar(caminho.name, f))
            except HubError as e:
                recusados.append({"nome": caminho.name, "erro": str(e)})
        return {"arquivos": aceitos, "recusados": recusados}

    # O registro do Windows às vezes associa .js a text/plain, e o navegador recusaria os módulos.
    mimetypes.add_type("text/javascript", ".js")
    app.mount("/", StaticFiles(directory=PASTA_ESTATICA, html=True))
    return app
