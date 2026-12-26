/** Traduz o relatório da unificação (o mesmo do relatorio.json) em cartões, alertas, mapeamento e prévia. */
import { botao, h, icone, inteiro, plural } from './dom.js';

const COMO = {
  nome: 'Nome igual',
  sinonimo: 'Sinônimo',
  renomeada: 'Renomeada no esquema',
  posicao: 'Pela posição',
  extra: 'Coluna extra',
  descartada: 'Descartada',
  ignorada: 'Ignorada no esquema',
};

export function resumo(rel, abasPorArquivo) {
  // O relatório tem um item por aba; aqui interessa quantos arquivos entraram, ao menos em parte.
  let i = 0;
  const usados = abasPorArquivo.filter((n) => rel.arquivos.slice(i, (i += n)).some((a) => !a.erro)).length;
  const metrica = (rotulo, valor) => h('div', { class: 'metric' }, h('dt', { text: rotulo }), h('dd', { text: valor }));
  return h(
    'dl',
    { class: 'metrics' },
    metrica('Linhas unificadas', inteiro(rel.linhas)),
    metrica('Colunas', inteiro(rel.colunas)),
    metrica('Arquivos processados', usados === abasPorArquivo.length ? inteiro(usados) : `${usados} de ${abasPorArquivo.length}`),
    metrica('Vazias removidas', inteiro(rel.linhas_vazias_removidas)),
    metrica('Repetidas removidas', inteiro(rel.linhas_repetidas_removidas)),
  );
}

/** Lista de {nivel: erro|aviso|info, texto, detalhe, regra}. `regra` é a mudança que resolve o alerta. */
export function alertas(rel, regras) {
  const lista = [];
  const add = (nivel, texto, detalhe, regra) => lista.push({ nivel, texto, detalhe, regra });
  const ocorrencias = (nivel, arquivo, problemas, detalhe) => {
    for (const p of problemas.amostra) add(nivel, `Linha ${p.linha}, coluna "${p.coluna}": ${p.motivo}`, `${arquivo} · ${detalhe}`);
    const resto = problemas.total - problemas.amostra.length;
    if (resto > 0) add(nivel, `Mais ${plural(resto, 'ocorrência', 'ocorrências')} do mesmo tipo`, arquivo);
  };

  for (const a of rel.arquivos) {
    if (a.erro) {
      add('erro', a.erro, `${a.arquivo} · arquivo fora do resultado`);
      continue;
    }
    ocorrencias('aviso', a.arquivo, a.valores_invalidos, 'valor mantido como no original');
    ocorrencias('aviso', a.arquivo, a.valores_descartados, 'valor descartado');
    for (const texto of a.avisos) add('aviso', texto, a.arquivo);
    if (a.linhas_de_total > 0) {
      const n = plural(a.linhas_de_total, 'linha de total', 'linhas de total');
      if (regras.totais === 'descartar') add('info', `${n}: fora do resultado`, a.arquivo);
      else add('aviso', `${n}: dentro do resultado, pode duplicar somas`, a.arquivo, { totais: 'descartar' });
    }
    if (a.linhas_ocultas > 0) {
      add('info', `${plural(a.linhas_ocultas, 'linha oculta por filtro', 'linhas ocultas por filtro')}: ${regras.ocultas === 'descartar' ? 'fora do resultado' : 'incluída no resultado'}`, a.arquivo);
    }
  }
  if (rel.linhas_repetidas > 0) add('aviso', `${plural(rel.linhas_repetidas, 'linha repetida', 'linhas repetidas')} no resultado`, 'Resultado final', { remover_duplicadas: true });
  if (rel.linhas_vazias > 0) add('aviso', `${plural(rel.linhas_vazias, 'linha totalmente vazia', 'linhas totalmente vazias')} no resultado`, 'Resultado final', { remover_vazias: true });
  const ordem = { erro: 0, aviso: 1, info: 2 };
  return lista.sort((x, y) => ordem[x.nivel] - ordem[y.nivel]);
}

export function painelAlertas(lista, aoCorrigir) {
  return h(
    'ul',
    { class: 'issue-list', attrs: { 'aria-label': 'Alertas', tabindex: '0' } },
    lista.map((a) =>
      h(
        'li',
        { class: `issue issue-${a.nivel}` },
        icone(a.nivel === 'info' ? 'info' : 'alert', 18),
        h('div', {}, h('strong', { text: a.texto }), h('span', { class: 'hint', text: a.detalhe }), a.regra && botao('btn-outline btn-small', 'Remover e refazer', () => aoCorrigir(a.regra))),
      ),
    ),
  );
}

/** `aoLigar(origem, destino)`: transforma uma coluna extra em sinônimo de uma coluna do esquema. */
export function mapeamento(rel, colunasDoEsquema, aoLigar) {
  return rel.arquivos.map((a) => {
    const conta = (como) => a.colunas.filter((c) => c.como === como).length;
    const item = (c) =>
      h(
        'li',
        { class: 'mapping-item' },
        h('span', { class: 'path' }, h('strong', { text: c.origem }), c.destino === null ? ' → fora do resultado' : c.como === 'extra' ? ' → mantida' : ` → ${c.destino}`),
        h('span', { class: `tag tag-${c.como}`, text: COMO[c.como] ?? c.como }),
        (c.como === 'extra' || c.como === 'descartada') &&
          h(
            'select',
            { attrs: { 'aria-label': `Ligar ${c.origem} a uma coluna do esquema` }, on: { change: (ev) => ev.target.value && aoLigar(c.origem, ev.target.value) } },
            h('option', { text: 'Ligar a…', attrs: { value: '' } }),
            colunasDoEsquema.map((n) => h('option', { text: n, attrs: { value: n } })),
          ),
      );
    return h(
      'details',
      { class: 'mapping-file', attrs: { open: rel.arquivos.length <= 2 } },
      h(
        'summary',
        {},
        icone('file', 18),
        h('strong', { text: a.arquivo }),
        h('span', { class: 'hint', text: a.erro ? 'rejeitado' : `${inteiro(a.linhas_usadas)} de ${plural(a.linhas_lidas, 'linha usada', 'linhas usadas')}` }),
        a.erro && h('span', { class: 'tag tag-erro', text: 'Rejeitado' }),
        ['nome', 'sinonimo', 'extra'].map((k) => conta(k) > 0 && h('span', { class: `tag tag-${k}`, text: plural(conta(k), ...{ nome: ['nome igual', 'nomes iguais'], sinonimo: ['sinônimo', 'sinônimos'], extra: ['extra', 'extras'] }[k]) })),
        a.colunas_ausentes.length > 0 && h('span', { class: 'tag tag-ausente', text: plural(a.colunas_ausentes.length, 'ausente', 'ausentes') }),
      ),
      h('ul', { class: 'mapping-grid' }, a.colunas.map(item)),
      a.colunas_ausentes.length > 0 && h('p', { class: 'mapping-missing' }, 'Ausentes neste arquivo: ', a.colunas_ausentes.map((n) => h('span', { class: 'tag tag-ausente', text: n }))),
    );
  });
}

const NUMERO = /^-?\d+(\.\d+)?$/;

/** Valor canônico -> como se lê em português. Devolve [texto, classe]. */
function exibir(valor, tipo) {
  if (valor === '' || tipo === null || tipo === 'texto') return [valor, ''];
  if (tipo === 'decimal' || tipo === 'inteiro') {
    if (!NUMERO.test(valor)) return [valor, 'is-invalid'];
    const [int, frac] = valor.split('.');
    return [int.replace(/\B(?=(\d{3})+$)/g, '.') + (frac ? `,${frac}` : ''), 'is-number'];
  }
  if (tipo === 'booleano') return valor === 'TRUE' ? ['Sim', ''] : valor === 'FALSE' ? ['Não', ''] : [valor, 'is-invalid'];
  const m = /^(\d{4})-(\d\d)-(\d\d)( .+)?$/.exec(valor);
  return m ? [`${m[3]}/${m[2]}/${m[1]}${m[4] ?? ''}`, ''] : [valor, 'is-invalid'];
}

export function tabela(previa, total) {
  return h(
    'div',
    { class: 'preview-wrap' },
    h(
      'div',
      { class: 'table-scroll', attrs: { tabindex: '0', role: 'region', 'aria-label': 'Prévia dos dados unificados' } },
      h(
        'table',
        {},
        h('thead', {}, h('tr', {}, h('th', { text: '#', attrs: { scope: 'col' } }), previa.colunas.map((c) => h('th', { text: c.nome, attrs: { scope: 'col', title: c.nome } })))),
        h(
          'tbody',
          {},
          previa.linhas.map((linha, i) =>
            h('tr', {}, h('th', { text: String(i + 1), attrs: { scope: 'row' } }), linha.map((v, j) => {
              const [texto, classe] = exibir(v, previa.colunas[j].tipo);
              return h('td', { class: classe, text: texto, attrs: { title: classe === 'is-invalid' ? `Não convertido: ${v}` : texto || null } });
            })),
          ),
        ),
      ),
    ),
    total > previa.linhas.length && h('p', { class: 'hint', text: `Mostrando ${inteiro(previa.linhas.length)} de ${inteiro(total)} linhas. Os arquivos baixados têm todas.` }),
  );
}
