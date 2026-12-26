/** Chamadas à API local. Falhas viram Error com a mensagem do servidor, já em português. */

async function chamar(metodo, url, corpo) {
  const opcoes = { method: metodo, headers: { 'X-Hub-Dados': '1' } };
  if (corpo instanceof FormData) opcoes.body = corpo;
  else if (corpo !== undefined) {
    opcoes.headers['Content-Type'] = 'application/json';
    opcoes.body = JSON.stringify(corpo);
  }
  let resposta;
  try {
    resposta = await fetch(url, opcoes);
  } catch {
    throw new Error('O Hub não respondeu. Confira se ele ainda está aberto no terminal.');
  }
  if (!resposta.ok) {
    const { erro } = await resposta.json().catch(() => ({}));
    throw new Error(erro ?? `Erro ${resposta.status}.`);
  }
  return resposta;
}

const json = async (...args) => (await chamar(...args)).json();
const esq = (nome) => `/api/esquemas/${encodeURIComponent(nome)}`;

export const api = {
  arquivos: () => json('GET', '/api/arquivos'),
  enviar(arquivos) {
    const dados = new FormData();
    for (const a of arquivos) dados.append('arquivos', a, a.name);
    return json('POST', '/api/arquivos', dados);
  },
  remover: (id) => json('DELETE', `/api/arquivos/${id}`),
  limpar: () => json('DELETE', '/api/sessao'),
  abasDoEsquema: (nome) => json('GET', `/api/abas?esquema=${encodeURIComponent(nome)}`),
  esquemas: () => json('GET', '/api/esquemas'),
  esquema: (nome) => json('GET', esq(nome)),
  validarSinonimos: (nome, sinonimos) => json('POST', `${esq(nome)}/validar`, { sinonimos }),
  salvarSinonimos: (nome, sinonimos) => json('PUT', `${esq(nome)}/sinonimos`, { sinonimos }),
  unificar: (pedido) => json('POST', '/api/unificar', pedido),
  automacoes: () => json('GET', '/api/automacoes'),
  executar: (id) => json('POST', `/api/automacoes/${encodeURIComponent(id)}/executar`),
  execucao: (id) => json('GET', `/api/execucoes/${id}`),
  cancelar: (id) => json('POST', `/api/execucoes/${id}/cancelar`),
  usarPlanilhas: (id) => json('POST', `/api/execucoes/${id}/usar`),

  async baixar(formato) {
    const resposta = await chamar('GET', `/api/resultado/${formato}`);
    const nome = formato === 'relatorio' ? 'dados_unificados.relatorio.json' : `dados_unificados.${formato}`;
    const url = URL.createObjectURL(await resposta.blob());
    const a = document.createElement('a');
    a.href = url;
    a.download = nome;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
  },
};
