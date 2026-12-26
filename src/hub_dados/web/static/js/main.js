import { criarAutomacoes } from './automacoes.js';
import { botao, h, icone, trocar } from './dom.js';
import { criarUnificar } from './unificar.js';

const vivo = h('div', { class: 'live', attrs: { role: 'status', 'aria-live': 'polite' } });
const erros = h('div', { class: 'alerts', attrs: { role: 'alert' } });

const avisar = (texto) => {
  vivo.textContent = texto;
};
/** Mostra um erro (texto ou lista) no topo; null limpa. */
const falhar = (problema) => {
  const lista = problema === null ? [] : [problema].flat();
  trocar(erros, lista.length > 0 && [h('p', { class: 'alert-title', text: 'Atenção' }), h('ul', { class: 'alert' }, lista.map((t) => h('li', { text: t })))]);
  if (lista.length > 0) erros.scrollIntoView({ block: 'nearest' });
};

const unificar = criarUnificar({ avisar, falhar });
const automacoes = criarAutomacoes({
  avisar,
  falhar,
  aoUsar: async (resposta) => {
    mostrar(0);
    await unificar.receber(resposta);
  },
});

// ---- abas -----------------------------------------------------------------
const paineis = [unificar.raiz, automacoes.raiz];
const abas = [['Unificar', 'layers'], ['Automações', 'play']].map(([nome, ic], i) => {
  paineis[i].id = `painel-${i}`;
  paineis[i].setAttribute('role', 'tabpanel');
  paineis[i].setAttribute('aria-labelledby', `aba-${i}`);
  return botao('tab', [icone(ic, 16), nome], () => mostrar(i), { role: 'tab', id: `aba-${i}`, 'aria-controls': `painel-${i}` });
});
function mostrar(i) {
  abas.forEach((aba, j) => {
    aba.setAttribute('aria-selected', String(i === j));
    aba.tabIndex = i === j ? 0 : -1;
    paineis[j].hidden = i !== j;
  });
}
const barra = h(
  'div',
  {
    class: 'tabs',
    attrs: { role: 'tablist', 'aria-label': 'Seções do Hub' },
    on: {
      keydown: (ev) => {
        if (ev.key !== 'ArrowRight' && ev.key !== 'ArrowLeft') return;
        const outra = abas[1 - abas.indexOf(document.activeElement)];
        outra?.focus();
        outra?.click();
      },
    },
  },
  abas,
);
mostrar(0);

// ---- "Limpar tudo" com confirmação em dois cliques, como no design original --------
let espera;
const limpar = botao('btn-outline btn-clear', '', () => {
  const confirmado = limpar.classList.contains('is-confirming');
  confirmar(!confirmado);
  if (confirmado) unificar.limpar();
}, { title: 'Apaga os arquivos enviados e o resultado' });
function confirmar(sim) {
  clearTimeout(espera);
  limpar.classList.toggle('is-confirming', sim);
  trocar(limpar, icone('trash', 16), sim ? 'Clique de novo para apagar' : 'Limpar tudo');
  if (sim) espera = setTimeout(() => confirmar(false), 5000);
}
limpar.addEventListener('blur', () => confirmar(false));
confirmar(false);

document.getElementById('app').replaceChildren(
  h(
    'div',
    { class: 'app-viewport' },
    h('div', { class: 'brand-pill' }, icone('layers', 16), 'Hub de Dados'),
    h(
      'div',
      { class: 'main-card' },
      h(
        'header',
        { class: 'app-header' },
        h(
          'div',
          { class: 'header-left' },
          h('div', { class: 'tag-row' }, h('span', { class: 'tag-badge', text: 'NOVO PROCESSAMENTO' }), h('p', { class: 'privacy' }, icone('shield', 14), 'Tudo roda neste computador. Os arquivos temporários são apagados ao limpar ou fechar o Hub.')),
          h('h1', { class: 'main-title', text: 'Unifique seus dados' }),
          h('p', { class: 'main-subtitle', text: 'Combine diferentes fontes em um único arquivo, seguindo a estrutura que você definir.' }),
        ),
        h('div', { class: 'header-right' }, h('div', { class: 'steps-pill' }, h('span', { class: 'step-num', text: '3' }), h('span', { text: 'etapas simples' })), limpar),
      ),
      barra,
      vivo,
      erros,
      h('main', {}, paineis),
    ),
  ),
);

// Soltar um arquivo fora da área de envio não pode fazer o navegador sair do Hub.
for (const tipo of ['dragover', 'drop']) window.addEventListener(tipo, (ev) => ev.preventDefault());

unificar.iniciar();
automacoes.iniciar();
