"""Linha de comando: web, unificar, inspecionar, validar-esquema e gerar-esquema."""

import argparse
import importlib
import json
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

import yaml

from .core.matcher import chave_extra, ligar_colunas
from .core.pipeline import unificar
from .errors import HubError
from .logs import configurar_logs
from .readers import EXTENSOES, OpcoesLeitura, ler_arquivo
from .schema import carregar_esquema, localizar_esquema
from .writers import ESCRITORES, gravar, gravar_atomico

log = logging.getLogger(__name__)

OK, ERRO, PARCIAL = 0, 1, 3  # 2 é o código do argparse para uso incorreto


def expandir_entradas(entradas: Sequence[Path]) -> list[Path]:
    """Pastas viram a lista de planilhas dentro delas (sem subpastas, ocultos e temporários do Excel)."""
    arquivos: list[Path] = []
    for entrada in entradas:
        if entrada.is_dir():
            arquivos += sorted(
                p
                for p in entrada.iterdir()
                if p.is_file() and p.suffix.lower() in EXTENSOES and not p.name.startswith((".", "~$"))
            )
        elif entrada.is_file():
            arquivos.append(entrada)
        else:
            raise HubError(f"Arquivo ou pasta não encontrado: {entrada}")
    unicos = {p.resolve(): p for p in arquivos}
    if not unicos:
        raise HubError("Nenhuma planilha encontrada nas entradas informadas.")
    return list(unicos.values())


def _cmd_unificar(args: argparse.Namespace) -> int:
    saida: Path = args.saida
    relatorio = saida.with_name(f"{saida.stem}.relatorio.json")
    if saida.suffix.lower() not in ESCRITORES:
        raise HubError(f"Formato de saída não suportado. Use {', '.join(ESCRITORES)}.")
    # Tudo que pode dar errado com a saída é verificado antes do processamento.
    arquivos = expandir_entradas(args.entradas)
    if saida.resolve() in {a.resolve() for a in arquivos}:
        raise HubError("A saída não pode ser um dos arquivos de entrada.")
    if saida.resolve().parent in {e.resolve() for e in args.entradas if e.is_dir()}:
        raise HubError("A saída não pode ficar na pasta de entrada: seria lida como dado na próxima vez.")
    if saida.exists() and not args.sobrescrever:
        raise HubError(f"{saida} já existe. Use --sobrescrever ou outro nome.")

    esquema = carregar_esquema(localizar_esquema(args.esquema))
    resultado = unificar(arquivos, esquema)
    rel = resultado.relatorio
    if len(rel.rejeitados) == len(arquivos):
        raise HubError("Nenhum arquivo pôde ser usado.")
    if rel.rejeitados and not args.parcial:
        raise HubError(
            f"{len(rel.rejeitados)} arquivo(s) rejeitado(s); nada foi gravado. "
            "Corrija-os ou use --parcial para gravar só os demais."
        )

    gravar(resultado, saida)
    texto = json.dumps(rel.como_dict(), ensure_ascii=False, indent=2)
    gravar_atomico(relatorio, lambda p: p.write_text(texto, encoding="utf-8"))
    log.info("Resultado: %d linha(s) e %d coluna(s) em %s", rel.linhas, rel.colunas, saida)
    if rel.linhas_repetidas:
        log.warning("Há %d linha(s) repetida(s) no resultado.", rel.linhas_repetidas)
    log.info("Relatório: %s", relatorio)
    return PARCIAL if rel.rejeitados else OK


def _cmd_inspecionar(args: argparse.Namespace) -> int:
    """Mostra como cada coluna seria tratada, sem gravar nada."""
    esquema = carregar_esquema(localizar_esquema(args.esquema))
    codigo = OK
    for caminho in expandir_entradas(args.entradas):
        print(f"\n{caminho.name}")
        try:
            fonte = esquema.fonte_para(caminho.name)
            tabela = ler_arquivo(caminho, OpcoesLeitura(fonte.aba, fonte.linha_cabecalho))
            ligacoes, avisos = ligar_colunas(list(tabela.dados.columns), esquema, fonte)
        except HubError as e:
            print(f"  ERRO: {e}")
            codigo = ERRO
            continue
        print(f"  {len(tabela.dados)} linha(s)" + (f', aba "{tabela.aba}"' if tabela.aba else ""))
        for x in ligacoes:
            print(f"  {x.origem} -> {x.destino or '(fora do resultado)'} [{x.como}]")
        destinos = {x.destino for x in ligacoes}
        for c in esquema.colunas:
            if c.nome not in destinos:
                print(f"  (ausente) {c.nome}{' OBRIGATÓRIA' if c.obrigatoria else ''}")
                codigo = ERRO if c.obrigatoria else codigo
        for aviso in tabela.avisos + avisos:
            print(f"  aviso: {aviso}")
    return codigo


def _cmd_validar(args: argparse.Namespace) -> int:
    caminho = localizar_esquema(args.esquema)
    esquema = carregar_esquema(caminho)
    print(f"{caminho}: válido ({len(esquema.colunas)} colunas, {len(esquema.fontes)} fontes)")
    for c in esquema.colunas:
        print(f"  {c.nome} [{c.tipo.value}]{' obrigatória' if c.obrigatoria else ''}")
    return OK


def _cmd_gerar(args: argparse.Namespace) -> int:
    """Rascunho de esquema com os cabeçalhos das planilhas (só cabeçalhos, nenhum dado)."""
    if args.saida.exists():
        raise HubError(f"{args.saida} já existe; escolha outro nome.")
    nomes: dict[str, str] = {}
    for caminho in expandir_entradas(args.entradas):
        for coluna in ler_arquivo(caminho).dados.columns:
            nomes.setdefault(chave_extra(coluna), coluna)
    esquema = {
        "versao": 1,
        "nome": args.saida.stem,
        "colunas": [{"nome": n, "tipo": "texto", "sinonimos": []} for n in nomes.values()],
    }
    texto = (
        "# Rascunho gerado a partir dos cabeçalhos. Revise: junte nomes equivalentes em sinonimos,\n"
        "# ajuste a ordem, os tipos e marque obrigatoria: true quando for o caso.\n"
        + yaml.safe_dump(esquema, allow_unicode=True, sort_keys=False)
    )
    gravar_atomico(args.saida, lambda p: p.write_text(texto, encoding="utf-8"))
    print(f"Esquema gravado em {args.saida} ({len(nomes)} colunas).")
    return OK


def _cmd_web(args: argparse.Namespace) -> int:
    # Import tardio: os outros comandos não precisam carregar o servidor.
    from .web import criar_app
    from .web.servidor import servir

    raiz = Path.cwd()
    automacoes = []
    if (raiz / "automations" / "registro.py").is_file():
        sys.path.insert(0, str(raiz))
        automacoes = importlib.import_module("automations.registro").AUTOMACOES
    servir(criar_app(automacoes, raiz), args.porta, not args.sem_navegador)
    return OK


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hub-dados", description="Unifica planilhas com colunas padronizadas.")
    parser.add_argument("--detalhado", action="store_true", help="mostra logs de depuração")
    comandos = parser.add_subparsers(required=True, metavar="comando")

    def comando(nome: str, funcao, ajuda: str, entradas: bool = True) -> argparse.ArgumentParser:
        p = comandos.add_parser(nome, help=ajuda, description=ajuda)
        p.set_defaults(funcao=funcao)
        if entradas:
            p.add_argument("entradas", nargs="+", type=Path, help="planilhas ou pastas")
        return p

    p = comando("unificar", _cmd_unificar, "Unifica as planilhas em um arquivo só.")
    p.add_argument("-e", "--esquema", default="padrao", help="nome em config/schemas ou caminho (padrão: padrao)")
    p.add_argument(
        "-s",
        "--saida",
        type=Path,
        default=Path("data/saida/dados_unificados.xlsx"),
        help="a extensão define o formato: .xlsx, .csv, .json ou .sql",
    )
    p.add_argument("--sobrescrever", action="store_true", help="substitui a saída se ela já existir")
    p.add_argument("--parcial", action="store_true", help="grava mesmo que algum arquivo seja rejeitado")

    p = comando("inspecionar", _cmd_inspecionar, "Mostra como cada coluna será tratada, sem gravar nada.")
    p.add_argument("-e", "--esquema", default="padrao")

    p = comando("validar-esquema", _cmd_validar, "Confere um esquema YAML.", entradas=False)
    p.add_argument("esquema", nargs="?", default="padrao")

    p = comando("gerar-esquema", _cmd_gerar, "Cria um rascunho de esquema com os cabeçalhos das planilhas.")
    p.add_argument("-s", "--saida", type=Path, required=True, help="ex.: config/schemas/vendas.yaml")

    p = comando("web", _cmd_web, "Abre o Hub no navegador.", entradas=False)
    p.add_argument("--porta", type=int, default=8000)
    p.add_argument("--sem-navegador", action="store_true", help="não abre o navegador sozinho")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(errors="replace")  # terminais do Windows sem UTF-8 não podem derrubar o programa
    args = criar_parser().parse_args(argv)
    configurar_logs(args.detalhado)
    try:
        return args.funcao(args)
    except HubError as e:
        log.error("%s", e)
        return ERRO
    except Exception as e:
        # Só o tipo: a mensagem de um erro inesperado pode conter dados da planilha.
        log.error("Erro inesperado (%s). Use --detalhado para ver o rastreamento.", type(e).__name__)
        log.debug("Rastreamento:", exc_info=True)
        return ERRO
