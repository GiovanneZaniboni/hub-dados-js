/**
 * Montagem segura de DOM, vinda do design original. Todo texto entra como texto: não há caminho para
 * HTML bruto, e a CSP com Trusted Types bloqueia se alguém tentar.
 */

const PROIBIDOS = /^(on|srcdoc$|style$|href$|src$|action$|formaction$)/i;

export function h(tag, props = {}, ...filhos) {
  const el = document.createElement(tag);
  if (props.class) el.className = props.class;
  if (props.text !== undefined) el.textContent = props.text;
  for (const [nome, valor] of Object.entries(props.attrs ?? {})) {
    if (valor === false || valor === null || valor === undefined) continue;
    if (PROIBIDOS.test(nome)) throw new Error(`Atributo não permitido: ${nome}`);
    el.setAttribute(nome, valor === true ? '' : valor);
  }
  for (const [tipo, acao] of Object.entries(props.on ?? {})) el.addEventListener(tipo, acao);
  el.append(...filhos.flat().filter((f) => f !== null && f !== undefined && f !== false));
  return el;
}

export const trocar = (el, ...filhos) => el.replaceChildren(...filhos.flat().filter((f) => f !== null && f !== undefined && f !== false));

export const botao = (classe, conteudo, aoClicar, attrs = {}) => h('button', { class: classe, attrs: { type: 'button', ...attrs }, on: { click: aoClicar } }, ...[conteudo].flat());

export const inteiro = (n) => n.toLocaleString('pt-BR');
export const plural = (n, um, varios) => `${inteiro(n)} ${n === 1 ? um : varios}`;

export function tamanho(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1).replace('.', ',')} KB`;
  return `${(bytes / 1024 ** 2).toFixed(1).replace('.', ',')} MB`;
}

const ICONES = {
  upload: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12',
  file: 'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6',
  layers: 'M12 2 2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5',
  check: 'M20 6 9 17l-5-5',
  alert: 'M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0zM12 9v4M12 17h.01',
  info: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 16v-4M12 8h.01',
  shield: 'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z',
  download: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3',
  trash: 'M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2',
  arrowDown: 'M12 5v14M19 12l-7 7-7-7',
  arrowRight: 'M5 12h14M12 5l7 7-7 7',
  table: 'M3 3h18v18H3zM3 9h18M3 15h18M9 3v18',
  columns: 'M12 3h7a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-7m0-18H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h7m0-18v18',
  wand: 'M15 4V2M15 16v-2M8 9h2M20 9h2M17.8 11.8 19 13M17.8 6.2 19 5M12.2 6.2 11 5M3 21l9-9',
  play: 'M6 4l14 8-14 8z',
};

export function icone(nome, lado = 18) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  const attrs = { viewBox: '0 0 24 24', width: lado, height: lado, fill: 'none', stroke: 'currentColor', 'stroke-width': 2, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true' };
  for (const [k, v] of Object.entries(attrs)) svg.setAttribute(k, String(v));
  const path = document.createElementNS(ns, 'path');
  path.setAttribute('d', ICONES[nome]);
  svg.append(path);
  return svg;
}

let proximoId = 0;

/** Cartão de etapa do design original. */
export function cartao({ tag, titulo, desc, icone: nome, extra }, ...corpo) {
  const id = `t-${++proximoId}`;
  return h(
    'section',
    { class: 'stage-card', attrs: { 'aria-labelledby': id } },
    h(
      'div',
      { class: 'card-top' },
      h('div', { class: 'card-top-left' }, h('div', { class: 'stage-icon' }, icone(nome, 20)), h('div', {}, h('span', { class: 'stage-tag', text: tag }), h('h2', { class: 'stage-title', text: titulo, attrs: { id } }))),
      extra,
    ),
    desc && h('p', { class: 'stage-desc', text: desc }),
    ...corpo,
  );
}

/** Abre um <dialog>. `montar(fechar)` devolve o conteúdo; o foco volta a quem abriu. */
export function dialogo(titulo, montar) {
  const quemAbriu = document.activeElement;
  const d = h('dialog', { class: 'dialog', attrs: { 'aria-labelledby': 'titulo-dialogo' } });
  d.append(h('h2', { text: titulo, attrs: { id: 'titulo-dialogo' } }), ...montar(() => d.close()));
  d.addEventListener('close', () => {
    d.remove();
    quemAbriu?.focus?.();
  });
  document.body.append(d);
  d.showModal();
}
