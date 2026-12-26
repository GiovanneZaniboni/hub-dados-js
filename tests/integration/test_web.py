"""API do Hub Web."""

import io
import json
import sys
import time

import openpyxl
import pytest
import yaml
from fastapi.testclient import TestClient

from hub_dados.limits import Limites
from hub_dados.web import Automacao, criar_app

YAML = """# comentário do topo
nome: vendas
colunas:
  - nome: Nome  # quem comprou
    sinonimos: [cliente]
  - nome: Valor
    tipo: decimal
    sinonimos: [preco]
"""


@pytest.fixture
def pasta(tmp_path):
    (tmp_path / "vendas.yaml").write_text(YAML, encoding="utf-8")
    return tmp_path


@pytest.fixture
def cliente(pasta):
    app = criar_app(raiz=pasta, pasta_esquemas=pasta, limites=Limites(max_bytes_arquivo=20_000))
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Hub-Dados": "1"}) as c:
        yield c


def enviar(cliente, *arquivos):
    return cliente.post("/api/arquivos", files=[("arquivos", a) for a in arquivos]).json()


def excel(**abas) -> bytes:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for nome, linhas in abas.items():
        ws = wb.create_sheet(nome)
        for linha in linhas:
            ws.append(linha)
    saida = io.BytesIO()
    wb.save(saida)
    return saida.getvalue()


def unificar(cliente, arquivos, **outros):
    return cliente.post("/api/unificar", json={"esquema": "vendas", "arquivos": arquivos, **outros})


def test_varias_abas_do_mesmo_arquivo(cliente):
    dados = excel(Jan=[["cliente", "preco"], ["Ana", 1], ["Bia", 2]], Fev=[["Nome", "Valor"], ["Caio", 3]], Vazia=[])
    [a] = enviar(cliente, ("loja.xlsx", dados))["arquivos"]
    assert [(x["nome"], x["linhas"], bool(x["erro"]), x["padrao"]) for x in a["abas"]] == [
        ("Jan", 2, False, True),
        ("Fev", 1, False, False),
        ("Vazia", 0, True, False),
    ]
    r = unificar(cliente, [{"id": a["id"], "abas": ["Jan", "Fev"]}]).json()
    assert [x["arquivo"] for x in r["relatorio"]["arquivos"]] == ["loja.xlsx (Jan)", "loja.xlsx (Fev)"]
    assert r["previa"]["linhas"] == [
        ["Ana", "1", "loja.xlsx (Jan)"],
        ["Bia", "2", "loja.xlsx (Jan)"],
        ["Caio", "3", "loja.xlsx (Fev)"],
    ]


def test_envio_recusa_so_os_ruins_e_distingue_nomes_iguais(cliente):
    r = enviar(
        cliente,
        ("a.csv", b"cliente\nAna\n"),
        ("../../a.csv", b"cliente\nBia\n"),
        ("x.pdf", b"%PDF"),
        ("grande.csv", b"x" * 20_001),
    )
    assert [a["nome"] for a in r["arquivos"]] == ["a.csv", "a (2).csv"]
    assert [a["nome"] for a in r["recusados"]] == ["x.pdf", "grande.csv"]


def test_regras_e_sinonimos_da_execucao_nao_mudam_o_esquema(cliente, pasta):
    [a] = enviar(cliente, ("a.csv", b"comprador;Valor;cupom\nAna;1,5;X\nAna;1,5;X\nTotal;3;\n"))["arquivos"]
    regras = {
        "ocultas": "descartar",
        "totais": "descartar",
        "remover_vazias": True,
        "remover_duplicadas": True,
        "colunas_extras": "descartar",
    }
    r = unificar(cliente, [{"id": a["id"]}], sinonimos={"Nome": ["comprador"]}, regras=regras).json()
    assert r["previa"]["linhas"] == [["Ana", "1.5", "a.csv"]]
    assert r["relatorio"]["linhas_repetidas_removidas"] == 1
    assert (pasta / "vendas.yaml").read_text(encoding="utf-8") == YAML


def test_downloads(cliente):
    assert cliente.get("/api/resultado/xlsx").status_code == 400
    [a] = enviar(cliente, ("a.csv", b"cliente;preco\nAna;1,5\n"))["arquivos"]
    unificar(cliente, [{"id": a["id"]}])
    planilha = openpyxl.load_workbook(io.BytesIO(cliente.get("/api/resultado/xlsx").content)).active
    assert [c.value for c in planilha[2]] == ["Ana", 1.5, "a.csv"]
    assert json.loads(cliente.get("/api/resultado/relatorio").content)["linhas"] == 1
    assert cliente.get("/api/resultado/csv").status_code == cliente.get("/api/resultado/sql").status_code == 200
    # Um resultado novo não pode devolver o arquivo do anterior.
    [b] = enviar(cliente, ("b.csv", b"cliente\nBia\n"))["arquivos"]
    unificar(cliente, [{"id": b["id"]}])
    assert b"Bia" in cliente.get("/api/resultado/csv").content
    cliente.delete("/api/sessao")
    assert cliente.get("/api/resultado/csv").status_code == 400
    assert cliente.get("/api/arquivos").json() == {"arquivos": []}


def test_salvar_sinonimos_preserva_o_resto_do_yaml(cliente, pasta):
    novos = ["cliente", "no", "a: b", "2024-01-01", "1_000"]
    r = cliente.put("/api/esquemas/vendas/sinonimos", json={"sinonimos": {"Nome": novos}})
    assert r.json()["colunas"][0]["sinonimos"] == novos
    texto = (pasta / "vendas.yaml").read_text(encoding="utf-8")
    assert "# comentário do topo" in texto and "# quem comprou" in texto
    assert yaml.safe_load(texto)["colunas"][0]["sinonimos"] == novos
    assert "sinonimos: [preco]" in texto


@pytest.mark.parametrize("sinonimos", [{"Nome": ["preco"]}, {"Inexistente": ["x"]}])
def test_sinonimo_invalido_nao_e_salvo(cliente, pasta, sinonimos):
    r = cliente.put("/api/esquemas/vendas/sinonimos", json={"sinonimos": sinonimos})
    assert r.status_code == 400 and r.json()["erro"]
    assert (pasta / "vendas.yaml").read_text(encoding="utf-8") == YAML


def test_esquema_fora_da_pasta_nao_abre(cliente, pasta):
    (pasta / "sub").mkdir()
    (pasta / "sub" / "x.yaml").write_text(YAML, encoding="utf-8")
    for nome in ("sub/x", "sub%2Fx", "..%2Fvendas"):
        assert cliente.get(f"/api/esquemas/{nome}").status_code in (400, 404)
    assert unificar(cliente, [], esquema="sub/x").status_code == 400


def test_so_a_propria_interface_altera(cliente):
    assert cliente.delete("/api/sessao", headers={"X-Hub-Dados": ""}).status_code == 403
    assert cliente.get("/", headers={"Host": "malicioso.example"}).status_code == 400
    r = cliente.get("/")
    assert r.status_code == 200 and "script-src 'self'" in r.headers["content-security-policy"]


def esperar(cliente, execucao):
    limite = time.monotonic() + 20
    while execucao["status"] == "executando" and time.monotonic() < limite:
        time.sleep(0.05)
        execucao = cliente.get(f"/api/execucoes/{execucao['id']}").json()
    return execucao


def test_automacoes(pasta):
    modulos = {
        "coleta": "import os\n"
        "open(os.environ['HUB_PASTA_SAIDA'] + '/c.csv', 'w').write('cliente\\nAna\\n')\n"
        "print('ação')",
        "quebra": "raise SystemExit('deu errado')",
        "demora": "import time\nprint('início')\ntime.sleep(60)",
        "estoura": "import time\ntime.sleep(60)",
    }
    for nome, codigo in modulos.items():
        (pasta / f"aut_{nome}.py").write_text(codigo, encoding="utf-8")
    lista = [
        Automacao(n, n, "", f"aut_{n}", gera_planilhas=True, tempo_maximo_s=1 if n == "estoura" else 60)
        for n in modulos
    ]
    app = criar_app(lista, raiz=pasta, pasta_esquemas=pasta)
    with TestClient(app, base_url="http://localhost", headers={"X-Hub-Dados": "1"}) as c:

        def executar(nome):
            return c.post(f"/api/automacoes/{nome}/executar")

        e = esperar(c, executar("coleta").json())
        assert (e["status"], e["log"], e["planilhas"]) == ("sucesso", ["ação"], ["c.csv"])
        assert c.post(f"/api/execucoes/{e['id']}/usar").json()["arquivos"][0]["nome"] == "c.csv"

        e = esperar(c, executar("quebra").json())
        assert (e["status"], e["log"]) == ("falha", ["deu errado"])

        e = executar("demora").json()
        assert executar("coleta").status_code == 400  # uma por vez
        assert c.post(f"/api/execucoes/{e['id']}/cancelar").json()["status"] == "cancelada"

        e = esperar(c, executar("estoura").json())
        assert e["status"] == "falha" and "Tempo máximo" in e["log"][-1]
        assert executar("os").status_code == 400  # só as registradas


def test_registro_nao_exige_playwright(monkeypatch):
    monkeypatch.setitem(sys.modules, "playwright", None)
    monkeypatch.delitem(sys.modules, "automations.registro", raising=False)
    from automations.registro import AUTOMACOES

    assert len({a.id for a in AUTOMACOES}) == len(AUTOMACOES)
