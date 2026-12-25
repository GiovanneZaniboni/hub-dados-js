from dataclasses import replace

import openpyxl
import pytest

from hub_dados import HubError, unificar
from hub_dados.errors import LimiteError
from hub_dados.limits import LIMITES

NOME = {"nome": "Nome", "sinonimos": ["cliente", "razão social"]}
VALOR = {"nome": "Valor", "tipo": "decimal", "sinonimos": ["preco", "total"]}


def linhas(r):
    return r.dados.values.tolist()


def test_tres_sistemas_viram_uma_tabela(arquivo, esquema):
    e = esquema(NOME, VALOR, {"nome": "Fone", "sinonimos": ["celular"]})
    r = unificar(
        [
            arquivo("crm.csv", "cliente;celular;preco\nAna;1111;1.234,50\n"),
            arquivo("loja.csv", "Valor,NOME,Obs.\n20.5,Bia,oi\n"),
            arquivo("erp.csv", "Razão Social;obs\nCaio;x\n"),
        ],
        e,
    )
    assert list(r.dados.columns) == ["Nome", "Valor", "Fone", "Obs.", "Arquivo_Origem"]
    assert linhas(r) == [
        ["Ana", "1234.5", "1111", "", "crm.csv"],
        ["Bia", "20.5", "", "oi", "loja.csv"],
        ["Caio", "", "", "x", "erp.csv"],
    ]
    assert r.relatorio.arquivos[2].colunas_ausentes == ["Valor", "Fone"]


def test_conflito_mantem_o_primeiro_e_relata_a_linha_sem_expor_o_valor(arquivo, esquema):
    r = unificar([arquivo("a.csv", "valor;total\n20;30\n5;5,00\n;7\n")], esquema(VALOR))
    assert [li[0] for li in linhas(r)] == ["20", "5", "7"]
    d = r.relatorio.arquivos[0].valores_descartados
    assert (d.total, d.amostra[0]["linha"], d.amostra[0]["coluna"]) == (1, 2, "total")
    assert "30" not in str(r.relatorio.como_dict())


def test_renomear_vence_ligacao_automatica(arquivo, esquema):
    e = esquema(NOME, VALOR, fontes=[{"arquivo": "a*", "renomear": {"Líquido": "Valor"}, "ignorar": ["cliente"]}])
    r = unificar([arquivo("a.csv", "cliente;valor;liquido\nAna;1;2\n")], e)
    assert linhas(r) == [["", "2", "a.csv"]]


def test_casamento_por_posicao(arquivo, esquema):
    e = esquema("A", "B", fontes=[{"arquivo": "*", "casamento": "posicao"}])
    r = unificar([arquivo("a.csv", "x;y;z\n1;2;3\n")], e)
    assert list(r.dados.columns)[:3] == ["A", "B", "z"]
    assert linhas(r)[0][:3] == ["1", "2", "3"]


@pytest.mark.parametrize(("politica", "colunas"), [("manter", ["Nome", "Extra"]), ("descartar", ["Nome"])])
def test_colunas_extras(arquivo, esquema, politica, colunas):
    e = esquema(NOME, colunas_extras=politica, coluna_origem=None)
    assert list(unificar([arquivo("a.csv", "nome;Extra\nA;1\n")], e).dados.columns) == colunas


def test_rejeicao_nao_interrompe_os_demais(arquivo, esquema):
    ok = arquivo("ok.csv", "nome\nA\n")
    e = esquema({**NOME, "obrigatoria": True}, colunas_extras="erro")
    r = unificar([arquivo("falta.csv", "x\n1\n"), arquivo("extra.csv", "nome;z\nA;1\n"), ok], e)
    assert [a.arquivo for a in r.relatorio.rejeitados] == ["falta.csv", "extra.csv"]
    assert len(r.dados) == 1
    assert unificar([arquivo("falta.csv", "x\n1\n")], e).dados.empty


def test_padrao_e_obrigatoria_com_vazios(arquivo, esquema):
    e = esquema({**NOME, "obrigatoria": True}, {"nome": "UF", "padrao": "SP"}, {**VALOR, "padrao": "1.234"})
    r = unificar([arquivo("a.csv", "nome;uf;x\nA;RJ;1\n;;2\n")], e)
    assert [li[:3] for li in linhas(r)] == [["A", "RJ", "1.234"], ["", "SP", "1.234"]]
    assert any("obrigatória" in a for a in r.relatorio.arquivos[0].avisos)


def test_ocultas_e_totais(tmp_path, esquema):
    livro = openpyxl.Workbook()
    for linha in (["Nome", "Valor"], ["A", 1], ["B", 2], ["Total", 3]):
        livro.active.append(linha)
    livro.active.row_dimensions[3].hidden = True
    livro.save(tmp_path / "a.xlsx")

    def nomes(**regras):
        r = unificar([tmp_path / "a.xlsx"], esquema(NOME, VALOR, linhas=regras))
        assert (r.relatorio.arquivos[0].linhas_ocultas, r.relatorio.arquivos[0].linhas_de_total) == (1, 1)
        return r.dados["Nome"].tolist()

    assert nomes() == ["A", "Total"]
    assert nomes(totais="descartar") == ["A"]
    assert nomes(ocultas="manter") == ["A", "B", "Total"]


def test_correcoes(arquivo, esquema):
    regras = {"remover_vazias": True, "remover_duplicadas": True, "preencher_vazios": "N/D"}
    e = esquema(NOME, VALOR, "Obs", correcoes=regras)
    a = arquivo("a.csv", "nome;valor;obs;num\nA;1;;1\nB;;x;\n")
    b = arquivo("b.csv", "nome;valor;obs;num\nA;1,0;;1\n")
    r = unificar([a, b], e)
    # Repetida mesmo vindo de outro arquivo; colunas numéricas não recebem texto.
    assert [li[:4] for li in linhas(r)] == [["A", "1", "N/D", "1"], ["B", "", "x", ""]]
    assert r.relatorio.linhas_repetidas_removidas == 1
    assert r.relatorio.vazias_por_coluna == {"Valor": 1, "num": 1}


def test_coluna_de_origem_nunca_colide_e_nomes_perigosos(arquivo, esquema):
    r = unificar([arquivo("a.csv", "nome;Arquivo_Origem;__proto__;名前\nA;antigo;1;2\n")], esquema(NOME))
    assert list(r.dados.columns) == ["Nome", "Arquivo_Origem", "__proto__", "名前", "Arquivo_Origem_"]


def test_limites_e_lista_vazia(arquivo, esquema):
    a = arquivo("a.csv", "nome\n1\n2\n")
    with pytest.raises(LimiteError):
        unificar([a, a], esquema(NOME), replace(LIMITES, max_arquivos=1))
    with pytest.raises(LimiteError):
        unificar([a, a], esquema(NOME), replace(LIMITES, max_linhas_total=3))
    with pytest.raises(HubError):
        unificar([], esquema(NOME))


def test_volume(arquivo, esquema):
    texto = "nome;valor\n" + "".join(f"Pessoa {i};{i},5\n" for i in range(100_000))
    r = unificar([arquivo("g.csv", texto)], esquema(NOME, VALOR))
    assert len(r.dados) == 100_000
    assert linhas(r)[-1][:2] == ["Pessoa 99999", "99999.5"]
