# Hub de Dados

Unifica planilhas (`.xlsx`, `.xls`, `.xlsm`, `.csv`, `.tsv`, `.txt`) em uma só, com colunas padronizadas por um **esquema YAML**. Exporta em Excel, CSV, JSON ou SQL (SQLite) e grava um relatório do que foi ajustado.

> **Colunas provisórias:** a lista em [`config/schemas/padrao.yaml`](config/schemas/padrao.yaml) ainda não é a definitiva. Para trocá-la, edite só esse arquivo.

O app antigo, que roda no navegador com dois cliques, continua funcionando em [`legacy/web`](legacy/web/README.md).

## Instalação

Requer Python 3.11 ou mais novo.

```bash
python -m venv .venv
```

Ative o ambiente (Windows: `.venv\Scripts\activate`; Linux/macOS: `source .venv/bin/activate`) e instale:

```bash
pip install -e .
```

## Hub no navegador

```bash
python app.py
```

Abre `http://127.0.0.1:8000`, só neste computador. Use `--porta 8080` se a porta estiver ocupada, `--sem-navegador` para não abrir a janela e Ctrl+C para encerrar.

- **Unificar:** arraste as planilhas, marque uma ou mais abas, confira o esquema e as regras e clique em *Unificar*. A tela mostra o resumo, os alertas, a ligação das colunas e uma prévia, com download em Excel, CSV, SQL e o relatório em JSON.
- **Sinônimos:** *Usar só agora* vale até trocar de esquema ou recarregar a página; *Salvar no esquema* grava no YAML e preserva os comentários. Uma coluna extra pode ser ligada a uma do esquema direto no mapeamento.
- **Automações:** executa as automações registradas, com status e log. As planilhas coletadas podem ir direto para a unificação.

Os arquivos enviados ficam em uma pasta temporária, apagada em *Limpar tudo* ou ao encerrar o Hub. Ele atende uma pessoa por vez e não tem login: não o exponha na rede.

## Linha de comando

Coloque as planilhas em `data/entrada/` (o conteúdo dessa pasta e de `data/saida/` nunca vai para o Git).

Veja como cada coluna será tratada, sem gravar nada:

```bash
hub-dados inspecionar data/entrada
```

Unifique:

```bash
hub-dados unificar data/entrada
```

O resultado vai para `data/saida/dados_unificados.xlsx`, com `dados_unificados.relatorio.json` ao lado.

| Opção de `unificar` | Efeito |
| --- | --- |
| `-e vendas` | Usa `config/schemas/vendas.yaml` (também aceita um caminho) |
| `-s data/saida/r.csv` | Escolhe a saída; a extensão define o formato: `.xlsx`, `.csv`, `.json`, `.sql` |
| `--sobrescrever` | Substitui a saída, se já existir |
| `--parcial` | Grava mesmo que algum arquivo seja rejeitado |

Códigos de saída: `0` tudo certo, `1` erro (nada gravado), `2` uso incorreto, `3` gravado sem os arquivos rejeitados.

Em Python:

```python
from hub_dados import carregar_esquema, unificar

resultado = unificar(["a.xlsx", "b.csv"], carregar_esquema("config/schemas/padrao.yaml"))
resultado.dados  # DataFrame do pandas, só com textos canônicos
resultado.relatorio  # avisos, valores não convertidos, arquivos rejeitados
```

## Esquema de colunas

```yaml
versao: 1
nome: vendas
colunas_extras: manter          # manter | descartar | erro
colunas:                        # a ordem aqui é a ordem do resultado
  - nome: Nome
    obrigatoria: true           # se faltar, o arquivo é rejeitado
    sinonimos: [cliente, razao social]
  - nome: Valor Total
    tipo: decimal               # texto | inteiro | decimal | data | data_hora | booleano
    sinonimos: [valor, vlr total]
  - nome: Estado
    padrao: SP                  # usado quando a célula ou a coluna está vazia
fontes:                         # exceções por arquivo; vale a primeira que combinar
  - arquivo: "crm_*.xlsx"
    aba: Clientes
    linha_cabecalho: 3
    renomear: { contato: Nome }
    ignorar: [Observação interna]
```

Todas as opções estão comentadas em [`padrao.yaml`](config/schemas/padrao.yaml). Acentos, maiúsculas, espaços e pontuação não importam ao comparar nomes.

**Trocar as colunas ou criar outro esquema:** gere um rascunho a partir dos cabeçalhos de planilhas reais, revise e valide.

```bash
hub-dados gerar-esquema data/entrada -s config/schemas/vendas.yaml
```

```bash
hub-dados validar-esquema vendas
```

A validação recusa opções desconhecidas, nomes repetidos e um mesmo sinônimo em duas colunas.

## Regras

| Situação | Comportamento |
| --- | --- |
| Ligação de colunas | `ignorar` > `renomear` > posição (se ligada) > nome > sinônimo > coluna extra |
| Duas colunas no mesmo destino | Fica o primeiro valor não vazio (`renomear` tem prioridade); os divergentes são contados no relatório |
| Valor que não converte para o tipo | Mantém o original e entra no relatório |
| `1.234` em CSV | Milhar ou decimal conforme o resto da coluna; sem pista, fica como está e é relatado. Resolva com `separador_decimal` |
| Datas com barras | Dia primeiro; mude com `ordem_data: mes_dia` |
| Data com hora em coluna `data` | Não é cortada: fica como está e é relatada. Use `data_hora` |
| Linhas ocultas por filtro | Descartadas por padrão (`linhas > ocultas`) |
| Linhas "Total"/"Subtotal" | Mantidas, com aviso (`linhas > totais`) |
| Cabeçalho | Excel: linha mais preenchida entre as 25 primeiras. CSV: primeira com conteúdo |
| Várias abas | Usa a maior e avisa; escolha com `aba` |
| Mescla vertical | O valor é repetido nas linhas de baixo |
| Fórmulas | Só o valor salvo é lido; sem valor, a célula fica vazia, com aviso |
| Coluna do tipo `texto` | Nunca vira número: `007` e CPF ficam intactos |

No CSV, os números usam ponto decimal. Para abrir no Excel em português, prefira `.xlsx`, que grava números e datas de verdade.

Limites: 50 arquivos, 100 MB e 1.048.576 linhas por arquivo, 2 milhões de linhas no total, 256 colunas ([`limits.py`](src/hub_dados/limits.py)). Não aceita `.xlsb` nem arquivos com senha.

## Automações com Playwright

```bash
pip install -e ".[automation]"
```

```bash
playwright install chromium
```

Exemplo completo (envia uma planilha a um site, baixa o resultado e o unifica). Usa o app de `legacy/web` como site, então dispensa internet e senha:

```bash
python -m automations.exemplo_fluxo
```

Para automatizar outro site, crie um arquivo em `automations/` com uma classe para ele. [`hub_web.py`](automations/hub_web.py) é o modelo:

```python
import os

from .base import Automacao


class Portal(Automacao):
    def entrar(self) -> None:
        self.page.goto("https://portal.exemplo.com")
        self.page.get_by_label("Usuário").fill(os.environ["PORTAL_USUARIO"])
        self.page.get_by_label("Senha").fill(os.environ["PORTAL_SENHA"])
        self.page.get_by_role("button", name="Entrar").click()

    def baixar_relatorio(self, destino):
        return self.baixar(self.page.get_by_role("button", name="Exportar").click, destino)
```

Senhas ficam em variáveis de ambiente, nunca no código. `HUB_NAVEGADOR_VISIVEL=1` mostra a janela e `HUB_NAVEGADOR=<caminho>` usa um Chrome ou Edge já instalado.

**Para a automação aparecer no Hub:** dê a ela uma função `main()`, grave as planilhas na pasta da variável `HUB_PASTA_SAIDA` e registre-a em [`registro.py`](automations/registro.py). O modelo é [`coleta_exemplo.py`](automations/coleta_exemplo.py); o que ela escrever com `print` vira o log.

## Desenvolvimento

```bash
pip install -e ".[dev,automation]"
```

```bash
pytest
```

`pytest -m "not e2e"` pula os testes que abrem o navegador. O estilo é conferido com `ruff check .` e `ruff format --check .`.

```
app.py               abre o Hub no navegador
config/schemas/      esquemas de colunas (YAML)
src/hub_dados/
  schema/            modelo e validação do esquema
  readers/           CSV, XLSX, XLS e detecção pelo conteúdo
  core/              ligação de colunas, conversão, unificação, correções, relatório
  writers/           XLSX, CSV, JSON, SQL
  web/               Hub: API (FastAPI) e interface em web/static
  cli.py             linha de comando
automations/         Playwright: base, modelos de site, exemplos e registro do Hub
tests/               unit, integration e e2e (compara com o app antigo)
legacy/web/          app antigo em JavaScript, com testes próprios
```

Segurança e privacidade: [SECURITY.md](SECURITY.md).
