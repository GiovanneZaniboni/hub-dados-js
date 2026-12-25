"""Erros esperados. As mensagens são seguras de exibir: nunca contêm valores das planilhas."""


class HubError(Exception):
    """Base de todos os erros previstos pelo Hub."""


class LimiteError(HubError):
    """O arquivo passa de um limite defensivo."""


class LeituraError(HubError):
    """O arquivo não pôde ser lido."""


class EsquemaError(HubError):
    """O esquema YAML é inválido."""


class PadronizacaoError(HubError):
    """O arquivo não atende ao esquema (ex.: falta uma coluna obrigatória)."""
