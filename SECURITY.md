# Segurança

Vale para a versão Python. O app antigo tem o próprio modelo em [legacy/web/SECURITY.md](legacy/web/SECURITY.md).

**O que mudou em relação ao app web:** a versão Python usa bibliotecas de terceiros e grava o resultado e o relatório em disco. Cuide desses arquivos conforme a política de dados pessoais (LGPD) da empresa.

| Risco | Proteção |
| --- | --- |
| Vazamento de dados | O pacote `hub_dados` não acessa a internet; o Hub só aceita conexões do próprio computador. Só as automações em `automations/` abrem sites, e apenas os que você programar |
| Dados em logs | Logs e relatório trazem nomes de arquivos e colunas, linhas e contagens, nunca valores de células |
| Dados no Git | O conteúdo de `data/` e o `.env` são ignorados |
| Injeção de fórmula | CSV recebe `'` antes de `= + - @`; no `.xlsx`, texto nunca vira fórmula |
| Injeção de SQL no script gerado | Nomes e valores são escapados; testado no SQLite |
| Zip bomb, DTD/XXE, XML corrompido | Tamanho, número de entradas, CRC e ausência de DTD são verificados antes da leitura |
| Macros | Nunca são lidas nem executadas |
| Arquivo enorme | Limites de tamanho, linhas, colunas e área |
| Saída pela metade | Gravação em arquivo temporário, trocado só no final; nada é sobrescrito sem `--sobrescrever` |
| Outro site aberto no navegador tentando usar o Hub | Endereço de host conferido, cabeçalho próprio exigido em toda alteração e nenhum CORS liberado |
| HTML ou script em planilha exibida no Hub | Tudo entra como texto; CSP estrita com Trusted Types |
| Arquivos enviados ao Hub | Pasta temporária com nomes gerados, apagada ao limpar ou encerrar. Se o processo for morto à força, apague as pastas `hub-*` do diretório temporário do sistema |
| Execução de comandos pelo Hub | Só as automações de `automations/registro.py`, uma por vez, com tempo máximo |
| Esquema YAML malicioso | Carregado com `SafeLoader` e validado |

Para relatar uma vulnerabilidade, fale em particular com o responsável pelo repositório.
