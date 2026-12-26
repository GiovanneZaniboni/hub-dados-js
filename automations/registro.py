"""
Automações que aparecem no Hub. Para criar uma: escreva um módulo com main() em automations/, grave as
planilhas na pasta HUB_PASTA_SAIDA (veja coleta_exemplo.py) e acrescente uma entrada aqui.
"""

from hub_dados.web import Automacao

AUTOMACOES = [
    Automacao(
        id="coleta-exemplo",
        nome="Coleta de exemplo",
        descricao="Abre um site, baixa uma planilha fictícia e a deixa pronta para unificar.",
        modulo="automations.coleta_exemplo",
        gera_planilhas=True,
        tempo_maximo_s=120,
    ),
    Automacao(
        id="teste-hub",
        nome="Teste do Hub",
        descricao="Abre uma cópia separada do Hub, envia planilhas, unifica e confere o resultado.",
        modulo="automations.teste_hub",
        tipo="teste",
        tempo_maximo_s=180,
    ),
]
