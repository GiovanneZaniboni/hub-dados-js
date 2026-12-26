/** Aba "Automações": dispara as automações registradas e acompanha status e log. */
import { api } from './api.js';
import { botao, cartao, h, icone, plural, trocar } from './dom.js';

const STATUS = { executando: 'Executando…', sucesso: 'Concluída', falha: 'Falhou', cancelada: 'Cancelada' };
const INTERVALO_MS = 700;

export function criarAutomacoes({ avisar, falhar, aoUsar }) {
  let lista = [];
  let execucao = null;
  let temporizador;

  const cartoes = h('div', { class: 'auto-grid' });
  const status = h('div', { class: 'run-head' });
  const log = h('pre', { class: 'log', attrs: { tabindex: '0', role: 'log', 'aria-label': 'Log da execução' } });
  const painel = cartao({ tag: 'EXECUÇÃO', titulo: 'Status e log', icone: 'play' }, status, log);
  const raiz = h('div', {}, cartoes, painel);

  const tentar = async (acao) => {
    falhar(null);
    try {
      await acao();
    } catch (e) {
      falhar(e.message);
    }
  };

  function desenhar() {
    const rodando = execucao?.status === 'executando';
    const semPlaywright = lista.some((a) => !a.disponivel);
    trocar(
      cartoes,
      lista.map((a) =>
        cartao(
          { tag: a.tipo === 'teste' ? 'TESTE' : 'COLETA', titulo: a.nome, icone: a.tipo === 'teste' ? 'check' : 'download' },
          h('p', { class: 'stage-desc', text: a.descricao }),
          botao('btn-pill', [icone('play', 14), 'Executar'], () => tentar(async () => { acompanhar(await api.executar(a.id)); }), { disabled: rodando || !a.disponivel, 'aria-label': `Executar ${a.nome}` }),
        ),
      ),
      lista.length === 0 && h('p', { class: 'hint', text: 'Nenhuma automação registrada. Veja automations/registro.py.' }),
      semPlaywright &&
        h('div', { class: 'note' }, 'Para usar as automações, instale o Playwright e reinicie o Hub: ', h('code', { class: 'code', text: 'pip install -e ".[automation]"' }), ' e ', h('code', { class: 'code', text: 'playwright install chromium' })),
    );
    painel.hidden = !execucao;
    if (!execucao) return;
    const nome = lista.find((a) => a.id === execucao.automacao)?.nome ?? execucao.automacao;
    const n = execucao.planilhas.length;
    trocar(
      status,
      h('strong', { text: nome }),
      h('span', { class: `status status-${execucao.status}`, text: STATUS[execucao.status], attrs: { role: 'status' } }),
      h('span', { class: 'hint', text: `${String(execucao.duracao_s).replace('.', ',')} s` }),
      rodando && botao('btn-outline btn-clear btn-small', 'Cancelar', () => tentar(async () => { acompanhar(await api.cancelar(execucao.id)); })),
      n > 0 && botao('btn-lime btn-small', [icone('layers', 16), `Usar ${plural(n, 'planilha', 'planilhas')} na unificação`], () => tentar(async () => aoUsar(await api.usarPlanilhas(execucao.id)))),
    );
    const noFim = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
    log.textContent = execucao.log.join('\n') || 'Aguardando a primeira mensagem…';
    if (noFim) log.scrollTop = log.scrollHeight;
  }

  function acompanhar(nova) {
    const terminou = execucao?.id === nova.id && execucao.status === 'executando' && nova.status !== 'executando';
    execucao = nova;
    desenhar();
    if (terminou) avisar(`Automação: ${STATUS[nova.status]}`);
    clearTimeout(temporizador);
    if (nova.status === 'executando') {
      temporizador = setTimeout(() => tentar(async () => acompanhar(await api.execucao(nova.id))), INTERVALO_MS);
    }
  }

  desenhar();
  return {
    raiz,
    iniciar: () =>
      tentar(async () => {
        lista = (await api.automacoes()).automacoes;
        const execucoes = await Promise.all(lista.filter((a) => a.ultima_execucao).map((a) => api.execucao(a.ultima_execucao)));
        const recente = execucoes.sort((a, b) => b.inicio - a.inicio)[0];
        if (recente) acompanhar(recente);
        else desenhar();
      }),
  };
}
