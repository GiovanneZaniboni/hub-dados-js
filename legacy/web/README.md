# Hub de Dados (versão JavaScript puro)

> Versão antiga, mantida para quem usa pelo navegador. A versão principal, em Python, está na [raiz do repositório](../../README.md). Os comandos abaixo partem desta pasta (`legacy/web`).

Unifica planilhas (`.xlsx`, `.xls`, `.xlsm`, `.csv`, `.tsv`) a partir de um **modelo** de colunas: casa colunas por nome e sinônimos (ou por posição), consolida as linhas, mostra inconsistências e exporta em Excel, CSV, JSON ou SQL (SQLite).

Pensado para uso interno em empresa com dados sensíveis (LGPD):

- **100% local**: roda inteiro no navegador. Nenhum dado é enviado a lugar nenhum (`connect-src 'none'`).
- **Sem persistência**: tudo fica só em memória; fechar a aba apaga. O botão "Limpar tudo" apaga na hora.
- **Só HTML, CSS e JavaScript**: sem TypeScript, sem build, sem Python, sem backend.
- **Zero dependências**: nenhum pacote de terceiros, nem para rodar nem para testar. Não existe `npm install`, `node_modules` nem `package-lock.json` para auditar. Todo o código que roda está nesta pasta e é legível.

Guia para quem vai usar: [docs/GUIA-DE-USO.md](docs/GUIA-DE-USO.md). Modelo de segurança: [SECURITY.md](SECURITY.md). Como distribuir/publicar: [docs/DEPLOY.md](docs/DEPLOY.md).

## Como usar

**Dê dois cliques em `index.html`.** Funciona direto no Chrome ou no Edge, sem instalar nada e sem internet.

Para publicar em um servidor interno, copie a pasta (`index.html`, `css/`, `js/`) para o servidor web estático: veja [docs/DEPLOY.md](docs/DEPLOY.md).

Fluxo: (1) escolha o **modelo** (define as colunas de destino); (2) adicione os **arquivos**; (3) confira avisos, ajuste o mapeamento, a estrutura e as correções; (4) exporte.

## Requisitos

- **Para usar:** Chrome ou Edge atualizados (usa `DecompressionStream`/`CompressionStream` nativos para ler e gravar `.xlsx`).
- **Para rodar os testes:** Node.js 22 ou mais novo. Nada mais.

## O que é verificado e avisado (nada é descartado em silêncio)

| Situação | Comportamento |
| --- | --- |
| Duas colunas de origem no mesmo destino com valores diferentes | Mantém o primeiro, **conta e lista** os descartados |
| Coluna sem par no modelo | Preservada como coluna nova |
| Linha com mais campos que o cabeçalho | Cria colunas extras e avisa |
| Arquivo ilegível, grande demais ou formato não suportado | Rejeitado com mensagem; não entra vazio na fila |
| Cabeçalhos vazios/duplicados | `Coluna_N`, `Nome (2)` |
| Datas do Excel | Convertidas para `AAAA-MM-DD` (e hora, se houver) |
| Colunas 100% numéricas | Exportadas como número no `.xlsx`; poupadas do "preencher vazios" |
| Zeros à esquerda (`007`) | Preservados como texto |
| Linhas ocultas por filtro (`.xlsx`/`.xls`) | Identificadas e **ignoradas por padrão**, com caixa de seleção por arquivo para incluí-las |
| Linhas de "Total"/"Subtotal" junto dos dados | Identificadas; ficam no resultado, com caixa de seleção por arquivo para excluí-las |
| Células mescladas na vertical (ex.: uma "Região" que agrupa várias linhas) | O valor é repetido nas linhas de baixo, com aviso. Mesclagens de uma linha só (títulos) são ignoradas |
| Fórmula sem valor calculado guardado | Fica vazia, com aviso para abrir no Excel e salvar de novo (o Hub não recalcula fórmulas) |

Formatos aceitos: `.xlsx`, `.xls` (Excel 97-2003), `.xlsm` (só os valores; macros nunca são lidas nem executadas), `.csv`, `.tsv`, `.txt`. O formato real é reconhecido pelo **conteúdo**, não pela extensão: um `.xlsx` renomeado para `.xls` (ou o contrário) funciona, um `.xls` que na verdade é texto delimitado é lido como CSV (com aviso) e um `.xls` que na verdade é página HTML recebe uma mensagem explicando. **`.xlsb` e Excel anterior ao 97 não são suportados** (salve como `.xlsx`). Filtros automáticos, tabelas do Excel, linhas de totais e fórmulas são aceitos: só o **valor** de cada célula é lido.

Limites (ajustáveis, no máximo 4x): 50 arquivos, 100 MB por arquivo, 1.048.576 linhas por arquivo (o máximo do Excel), 2 milhões no total, 256 colunas, 32.767 caracteres por célula.

## Embutir em outra página

```html
<link rel="stylesheet" href="css/fonts.css" />
<link rel="stylesheet" href="css/styles.css" />
<div id="hub"></div>
<!-- Depois: os scripts de js/ na mesma ordem do index.html, exceto js/main.js,
     e um arquivo seu com o código abaixo (a CSP não permite script inline). -->
```

```js
const hub = Hub.mountHub(document.getElementById('hub'), {
  limits: { maxFiles: 10 },
  onChange: (grid) => console.log(grid ? grid.rows.length : null),
});
hub.getResult(); // { columns, rows, sourceColumn } | null
hub.destroy();   // apaga os dados da memória e desmonta
```

O núcleo (`js/core`, `js/io`, `js/export`, `js/state`) não depende de DOM e pode ser usado sem a interface (`Hub.store.createStore`, `Hub.fileReader.readBytes`, `Hub.merge.mergeTables`, `Hub.textFormats.buildCsv`...). Ao embutir, mantenha a CSP do `index.html` (veja SECURITY.md).

## Estrutura

```
index.html        página única, com a CSP estrita
css/              styles.css (tema roxo, claro/escuro automático), fonts.css (fonte embutida), licença da fonte
js/core           tipos, limites, texto, matcher (sinônimos), merge, pipeline (estrutura, correções, diagnóstico)
js/io             zip.js (ZIP próprio), xml.js (XML próprio), leitores CSV (RFC 4180), XLSX (zip + XML) e XLS (OLE2 + BIFF8), todos com limites
js/export         CSV/JSON/SQL e escritor XLSX (sem fórmulas)
js/state          store em memória, com resultado derivado e memoizado
js/ui             interface (DOM seguro, sem innerHTML), diálogos e dados de exemplo
js/main.js        monta o app em #app
tests             runner e asserções próprios (sem dependências), specs, executores Node e navegador
```

Os arquivos de `js/` são *scripts clássicos* que compartilham um único objeto global `Hub` (um por módulo: `Hub.merge`, `Hub.zip`...), carregados em ordem pelo `index.html`. Isso é o que permite abrir por duplo clique (módulos ES são bloqueados em `file://`).

## Testes

```bash
node tests/node/run.js        # lógica, exportação, SQLite real, política de segurança (sem DOM)
node tests/run-browser.js     # tudo, incluindo XLSX e interface, em Chrome/Edge real (headless)
npm test                      # os dois (os scripts só chamam node, não instalam nada)
```

Os testes de segurança falham se alguém introduzir `innerHTML`, `fetch`, `eval`, storage, workers, `unsafe-inline` na CSP, `require`/`import`, dependências etc. Se o navegador não for achado automaticamente: `set CHROME_PATH=C:\caminho\chrome.exe` (Windows).

Também dá para abrir `tests/browser/index.html` direto no navegador e ver o resultado na tela.
