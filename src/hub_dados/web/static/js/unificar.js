/** Aba "Unificar": arquivos, esquema, regras e resultado. */
import { api } from './api.js';
import { botao, cartao, h, icone, plural, tamanho, trocar } from './dom.js';
import { alertas, mapeamento, painelAlertas, resumo, tabela } from './relatorio.js';
import { editarSinonimos } from './sinonimos.js';

export function criarUnificar({ avisar, falhar }) {
  const estado = {
    arquivos: [], // {id, nome, bytes, abas, escolhidas: Set}
    esquemas: [],
    esquema: null,
    alterado: false, // sinônimos em uso diferentes dos salvos
    regras: null,
    resultado: null,
    desatualizado: false,
    ocupado: '',
  };

  const raiz = h('div', {});
  const caixas = Object.fromEntries(['arquivos', 'esquema', 'regras', 'acao', 'final', 'alertas', 'previa', 'mapa'].map((k) => [k, h('div', { class: 'stack' })]));
  const selo = (n) => h('span', { class: 'step-index', text: String(n), attrs: { 'aria-hidden': 'true' } });
  const selos = [selo(1), selo(2), selo(3)];
  const guia = h('p', { class: 'guide-text' });

  // ---- ações ----------------------------------------------------------------

  /** Roda uma ação do servidor mostrando que está ocupado; erros aparecem no topo da página. */
  let fila = Promise.resolve();
  function comServidor(mensagem, acao) {
    // Uma de cada vez: um arquivo solto enquanto outra ação roda espera a vez, não se perde.
    fila = fila.then(() => executar(mensagem, acao));
    return fila;
  }

  async function executar(mensagem, acao) {
    estado.ocupado = mensagem;
    falhar(null);
    desenhar();
    try {
      return await acao();
    } catch (e) {
      falhar(e.message);
      return undefined;
    } finally {
      estado.ocupado = '';
      desenhar();
    }
  }

  const mudou = () => {
    estado.desatualizado = estado.resultado !== null;
  };

  async function receber({ arquivos, recusados }) {
    await marcarAbas(arquivos);
    if (arquivos.length > 0) mudou();
    if (recusados.length > 0) falhar(recusados.map((r) => `${r.nome}: ${r.erro}`));
    avisar(`${plural(arquivos.length, 'arquivo carregado', 'arquivos carregados')}.`);
  }

  /** Marca a aba citada no esquema ou, sem ela, a que tem mais dados. */
  async function marcarAbas(novos) {
    const { abas } = estado.esquema ? await api.abasDoEsquema(estado.esquema.nome) : { abas: {} };
    for (const a of novos) {
      const doEsquema = a.abas.find((x) => x.nome === abas[a.id] && !x.erro);
      const inicial = doEsquema ?? a.abas.find((x) => x.padrao && !x.erro) ?? a.abas.find((x) => !x.erro);
      a.escolhidas = new Set([inicial.nome]);
    }
    estado.arquivos.push(...novos.filter((a) => !estado.arquivos.includes(a)));
  }

  const enviar = (lista) => lista.length > 0 && comServidor(`Lendo ${plural(lista.length, 'arquivo', 'arquivos')}…`, async () => receber(await api.enviar(lista)));

  const remover = (a) =>
    comServidor('Removendo…', async () => {
      await api.remover(a.id);
      estado.arquivos = estado.arquivos.filter((x) => x !== a);
      mudou();
    });

  const escolherEsquema = (nome) =>
    comServidor('Abrindo o esquema…', async () => {
      usarEsquema(await api.esquema(nome), true);
      estado.regras = { ...estado.esquema.regras };
      await marcarAbas(estado.arquivos);
      mudou();
    });

  function usarEsquema(esquema, salvo) {
    estado.esquema = esquema;
    estado.alterado = !salvo;
  }

  const sinonimosEmUso = () => (estado.alterado ? Object.fromEntries(estado.esquema.colunas.map((c) => [c.nome, c.sinonimos])) : {});

  const participantes = () => estado.arquivos.filter((a) => a.escolhidas.size > 0);

  const unificar = () =>
    comServidor('Unificando…', async () => {
      const resposta = await api.unificar({
        esquema: estado.esquema.nome,
        // Com uma aba só não é preciso citá-la: a coluna de origem fica com o nome simples do arquivo.
        arquivos: participantes().map((a) => ({ id: a.id, abas: a.abas.length > 1 ? a.abas.map((x) => x.nome).filter((n) => a.escolhidas.has(n)) : [] })),
        sinonimos: sinonimosEmUso(),
        regras: estado.regras,
      });
      estado.resultado = { ...resposta, abasPorArquivo: participantes().map((a) => a.escolhidas.size) };
      estado.desatualizado = false;
      avisar(`Unificação concluída: ${plural(resposta.relatorio.linhas, 'linha', 'linhas')}.`);
    });

  const corrigir = (regra) => {
    Object.assign(estado.regras, regra);
    return unificar();
  };

  const ligar = (origem, destino) =>
    comServidor('Ligando a coluna…', async () => {
      const novos = Object.fromEntries(estado.esquema.colunas.map((c) => [c.nome, c.nome === destino ? [...c.sinonimos, origem] : c.sinonimos]));
      usarEsquema(await api.validarSinonimos(estado.esquema.nome, novos), false);
      mudou();
      avisar(`"${origem}" agora vale como ${destino}. Unifique de novo para aplicar.`);
    });

  const baixar = (formato) => comServidor('Preparando o arquivo…', () => api.baixar(formato));

  // ---- desenho ----------------------------------------------------------------

  const entrada = h('input', {
    class: 'visually-hidden',
    attrs: { type: 'file', id: 'arquivos', multiple: true, accept: '.xlsx,.xls,.xlsm,.csv,.tsv,.txt' },
    on: {
      change: () => {
        const lista = [...entrada.files];
        entrada.value = '';
        enviar(lista);
      },
    },
  });
  const area = h(
    'label',
    {
      class: 'dropzone',
      attrs: { for: 'arquivos' },
      on: {
        dragover: (ev) => { ev.preventDefault(); area.classList.add('is-over'); },
        dragleave: () => area.classList.remove('is-over'),
        drop: (ev) => { ev.preventDefault(); area.classList.remove('is-over'); enviar([...ev.dataTransfer.files]); },
      },
    },
    h('span', { class: 'dropzone-circle' }, icone('upload', 22)),
    h('span', { class: 'btn-pill', text: 'Escolher arquivos' }),
    h('span', { class: 'hint', text: 'ou arraste para cá · Excel ou CSV, até 100 MB cada' }),
  );

  function desenharArquivos() {
    const comAbas = (a) => {
      if (a.abas.length === 1) return null;
      const aviso = h('span', { class: 'hint', text: 'Nenhuma aba marcada: o arquivo fica fora.', attrs: { hidden: a.escolhidas.size > 0 } });
      return h(
        'fieldset',
        { class: 'sheet-list' },
        h('legend', { text: 'Abas para unificar' }),
        a.abas.map((x) =>
          h(
            'label',
            { class: `check${x.erro ? ' is-off' : ''}`, attrs: { title: x.erro } },
            h('input', {
              attrs: { type: 'checkbox', checked: a.escolhidas.has(x.nome), disabled: Boolean(x.erro || estado.ocupado) },
              on: {
                change: (ev) => {
                  if (ev.target.checked) a.escolhidas.add(x.nome);
                  else a.escolhidas.delete(x.nome);
                  mudou();
                  aviso.hidden = a.escolhidas.size > 0;
                  atualizar();
                },
              },
            }),
            `${x.nome} · ${x.erro ? 'sem dados' : plural(x.linhas, 'linha', 'linhas')}`,
          ),
        ),
        aviso,
      );
    };
    const unica = (a) => (a.abas.length === 1 ? `${a.abas[0].nome ? `aba ${a.abas[0].nome} · ` : ''}${plural(a.abas[0].linhas, 'linha', 'linhas')} · ` : '');
    trocar(
      caixas.arquivos,
      estado.arquivos.length > 0 &&
        h(
          'ul',
          { class: 'file-list', attrs: { 'aria-label': 'Arquivos enviados' } },
          estado.arquivos.map((a) =>
            h(
              'li',
              { class: 'chip' },
              h('div', { class: 'chip-main' }, h('strong', { text: a.nome }), h('span', { class: 'hint', text: `${unica(a)}${tamanho(a.bytes)}` })),
              botao('btn-ghost', 'Remover', () => remover(a), { 'aria-label': `Remover ${a.nome}`, disabled: Boolean(estado.ocupado) }),
              comAbas(a),
            ),
          ),
        ),
    );
  }

  function desenharEsquema() {
    const e = estado.esquema;
    trocar(
      caixas.esquema,
      h(
        'label',
        { class: 'field' },
        'Esquema',
        h(
          'select',
          { attrs: { disabled: Boolean(estado.ocupado) }, on: { change: (ev) => escolherEsquema(ev.target.value) } },
          !e && h('option', { text: 'Escolha…', attrs: { value: '' } }),
          estado.esquemas.map((x) => h('option', { text: x.erro ? `${x.nome} (com erro)` : x.nome, attrs: { value: x.nome, selected: x.nome === e?.nome, disabled: Boolean(x.erro) } })),
        ),
      ),
      e?.descricao && h('p', { class: 'hint', text: e.descricao }),
      e &&
        h(
          'ul',
          { class: 'synonyms', attrs: { 'aria-label': 'Colunas e sinônimos', tabindex: '0' } },
          e.colunas.map((c) => h('li', {}, h('strong', { text: c.nome }), c.obrigatoria && h('span', { class: 'tag tag-erro', text: 'obrigatória' }), c.sinonimos.map((s) => h('span', { class: 'tag tag-sinonimo', text: s })))),
        ),
      e && botao('btn-outline', [icone('columns', 16), 'Editar sinônimos'], () => editarSinonimos(e, (novo, salvo) => { usarEsquema(novo, salvo); mudou(); desenhar(); avisar(salvo ? 'Sinônimos salvos no esquema.' : 'Sinônimos em uso só nesta sessão.'); }), { disabled: Boolean(estado.ocupado) }),
      estado.alterado &&
        h(
          'div',
          { class: 'note' },
          'Sinônimos alterados e ainda não salvos no esquema.',
          h(
            'div',
            { class: 'banner-actions' },
            botao('btn-outline btn-small', 'Salvar no esquema', () => comServidor('Salvando…', async () => { usarEsquema(await api.salvarSinonimos(e.nome, sinonimosEmUso()), true); avisar('Sinônimos salvos no esquema.'); })),
            botao('btn-outline btn-small', 'Desfazer', () => comServidor('Desfazendo…', async () => { usarEsquema(await api.esquema(e.nome), true); mudou(); })),
          ),
        ),
    );
  }

  function desenharRegras() {
    const r = estado.regras;
    if (!r) return trocar(caixas.regras);
    const caixa = (texto, marcado, aplicar) =>
      h('label', { class: 'check' }, h('input', { attrs: { type: 'checkbox', checked: marcado, disabled: Boolean(estado.ocupado) }, on: { change: (ev) => { aplicar(ev.target.checked); mudou(); atualizar(); } } }), texto);
    return trocar(
      caixas.regras,
      caixa('Ignorar linhas ocultas por filtro', r.ocultas === 'descartar', (v) => { r.ocultas = v ? 'descartar' : 'manter'; }),
      caixa('Ignorar linhas de total', r.totais === 'descartar', (v) => { r.totais = v ? 'descartar' : 'manter'; }),
      caixa('Remover linhas vazias', r.remover_vazias, (v) => { r.remover_vazias = v; }),
      caixa('Remover linhas repetidas', r.remover_duplicadas, (v) => { r.remover_duplicadas = v; }),
      h(
        'label',
        { class: 'field' },
        'Colunas fora do esquema',
        h(
          'select',
          { attrs: { disabled: Boolean(estado.ocupado) }, on: { change: (ev) => { r.colunas_extras = ev.target.value; mudou(); atualizar(); } } },
          [['manter', 'Manter no fim'], ['descartar', 'Descartar'], ['erro', 'Recusar o arquivo']].map(([v, t]) => h('option', { text: t, attrs: { value: v, selected: r.colunas_extras === v } })),
        ),
      ),
      h('label', { class: 'field' }, 'Preencher textos vazios com', h('input', { attrs: { type: 'text', value: r.preencher_vazios ?? '', placeholder: 'deixar vazio', maxlength: 255 }, on: { input: (ev) => { r.preencher_vazios = ev.target.value || null; mudou(); atualizar(); } } })),
    );
  }

  function desenharAcao() {
    const n = participantes().reduce((t, a) => t + a.escolhidas.size, 0);
    trocar(
      caixas.acao,
      botao('btn-pill btn-wide', estado.ocupado || [icone('wand', 16), n > 0 ? `Unificar ${plural(n, 'planilha', 'planilhas')}` : 'Unificar'], unificar, { disabled: Boolean(estado.ocupado) || n === 0 || !estado.esquema }),
    );
  }

  const usados = () => estado.resultado.relatorio.arquivos.filter((a) => !a.erro).length;

  function desenharFinal() {
    if (!estado.resultado) {
      trocar(caixas.final, h('div', { class: 'final-empty' }, h('div', { class: 'doc-circle' }, icone('file', 28)), h('p', { class: 'hint', text: 'O resumo e os downloads aparecem aqui depois de unificar.' })));
      return;
    }
    const rel = estado.resultado.relatorio;
    const travado = Boolean(estado.ocupado) || usados() === 0;
    const situacao = usados() === 0 ? 'Nenhum arquivo pôde ser usado' : estado.desatualizado ? 'Feito com a configuração anterior' : 'Pronto para baixar';
    trocar(
      caixas.final,
      h(
        'div',
        { class: 'final-head' },
        h('div', { class: `doc-circle${travado ? '' : ' is-ready'}` }, icone('file', 28), usados() > 0 && !estado.desatualizado && h('span', { class: 'doc-check' }, icone('check', 12))),
        h('div', {}, h('strong', { text: 'dados_unificados' }), h('span', { class: 'hint', text: situacao })),
      ),
      estado.desatualizado && h('p', { class: 'note', text: 'Você mudou arquivos, sinônimos ou regras. Unifique de novo para atualizar.' }),
      resumo(rel, estado.resultado.abasPorArquivo),
      botao('btn-lime btn-wide', [icone('download', 16), 'Baixar Excel final'], () => baixar('xlsx'), { disabled: travado }),
      h(
        'div',
        { class: 'export-group' },
        h('span', { class: 'export-label', text: 'Outros formatos' }),
        botao('btn-outline', 'Relatório (.json)', () => baixar('relatorio'), { disabled: Boolean(estado.ocupado) }),
        botao('btn-outline', 'CSV', () => baixar('csv'), { disabled: travado }),
        botao('btn-outline', 'SQL', () => baixar('sql'), { disabled: travado }),
      ),
    );
  }

  function desenharResultado() {
    const r = estado.resultado;
    cartaoAlertas.hidden = cartaoMapa.hidden = !r;
    if (!r) {
      trocar(caixas.previa, h('p', { class: 'hint empty-preview', text: 'A prévia dos dados unificados aparece aqui.' }));
      return;
    }
    const lista = alertas(r.relatorio, r.regras);
    const conta = (nivel) => lista.filter((a) => a.nivel === nivel).length;
    trocar(
      caixas.alertas,
      lista.length === 0
        ? h('div', { class: 'banner banner-ok' }, h('div', { class: 'banner-icon' }, icone('check', 16)), h('div', { class: 'banner-body' }, h('strong', { text: 'Nenhum problema encontrado' })))
        : [
            h('div', { class: 'tag-row' }, conta('erro') > 0 && h('span', { class: 'tag tag-erro', text: plural(conta('erro'), 'erro', 'erros') }), conta('aviso') > 0 && h('span', { class: 'tag tag-extra', text: plural(conta('aviso'), 'aviso', 'avisos') }), conta('info') > 0 && h('span', { class: 'tag', text: plural(conta('info'), 'informação', 'informações') })),
            painelAlertas(lista, corrigir),
          ],
    );
    trocar(caixas.previa, usados() > 0 ? tabela(r.previa, r.relatorio.linhas) : h('p', { class: 'hint empty-preview', text: 'Não há dados: todos os arquivos foram rejeitados.' }));
    trocar(caixas.mapa, mapeamento(r.relatorio, estado.esquema.colunas.map((c) => c.nome), ligar));
  }

  function desenharGuia() {
    const passos = [estado.arquivos.length > 0, estado.esquema !== null, estado.resultado !== null && !estado.desatualizado];
    passos.forEach((feito, i) => {
      selos[i].classList.toggle('is-done', feito);
      trocar(selos[i], feito ? icone('check', 14) : String(i + 1));
    });
    let texto;
    if (estado.ocupado) texto = estado.ocupado;
    else if (!passos[0]) texto = 'Comece enviando as planilhas que você quer juntar.';
    else if (!passos[1]) texto = 'Escolha o esquema que define as colunas do resultado.';
    else if (!estado.resultado) texto = 'Confira as abas, os sinônimos e as regras. Depois, clique em Unificar.';
    else if (estado.desatualizado) texto = 'A configuração mudou. Unifique de novo para atualizar o resultado.';
    else if (alertas(estado.resultado.relatorio, estado.resultado.regras).some((a) => a.nivel !== 'info')) texto = 'Confira os alertas e, se estiver tudo certo, baixe o Excel final.';
    else texto = 'Tudo certo! Baixe o Excel final.';
    guia.textContent = texto;
  }

  /** Depois de mudar uma opção: não refaz os campos, para não perder o foco do teclado. */
  function atualizar() {
    desenharAcao();
    desenharFinal();
    desenharGuia();
  }

  let ultimoResultado;
  function desenhar() {
    raiz.setAttribute('aria-busy', String(Boolean(estado.ocupado)));
    desenharArquivos();
    desenharEsquema();
    desenharRegras();
    atualizar();
    // A tabela e o mapeamento são pesados e têm estado próprio (rolagem, itens abertos): só com dados novos.
    if (ultimoResultado !== estado.resultado) desenharResultado();
    ultimoResultado = estado.resultado;
  }

  // ---- montagem ----------------------------------------------------------------

  const seta = () => h('div', { class: 'connector-v', attrs: { 'aria-hidden': 'true' } }, h('span', { class: 'dash-v' }), icone('arrowDown', 14));
  const setaH = () => h('div', { class: 'connector-h', attrs: { 'aria-hidden': 'true' } }, h('span', { class: 'dash-h' }), icone('arrowRight', 14));

  const cartaoAlertas = cartao({ tag: 'VALIDAÇÃO', titulo: 'Alertas', icone: 'alert' }, caixas.alertas);
  const cartaoMapa = cartao({ tag: 'COLUNAS', titulo: 'Mapeamento por arquivo', icone: 'columns', desc: 'Como cada coluna foi tratada. Uma coluna extra pode ser ligada a uma do esquema e vira sinônimo.' }, caixas.mapa);
  raiz.append(
    h('div', { class: 'guide' }, h('span', { class: 'guide-icon' }, icone('arrowRight', 14)), guia),
    h(
      'div',
      { class: 'flow-grid' },
      h(
        'div',
        { class: 'col' },
        cartao({ tag: 'ETAPA 01', titulo: 'Arquivos', icone: 'layers', desc: 'Envie as planilhas e escolha as abas.', extra: selos[0] }, h('div', {}, entrada, area), caixas.arquivos),
        seta(),
        cartao({ tag: 'ETAPA 02', titulo: 'Esquema', icone: 'columns', desc: 'Define as colunas do resultado e os nomes que cada uma aceita.', extra: selos[1] }, caixas.esquema),
      ),
      setaH(),
      h(
        'div',
        { class: 'col' },
        cartao({ tag: 'ETAPA 03', titulo: 'Regras', icone: 'wand', desc: 'Valem só para esta unificação.', extra: selos[2] }, caixas.regras, caixas.acao),
        seta(),
        h('section', { class: 'stage-card final-card', attrs: { 'aria-label': 'Resumo' } }, caixas.final),
      ),
      setaH(),
      h('div', { class: 'col col-wide' }, cartaoAlertas, cartao({ tag: 'RESULTADO', titulo: 'Prévia dos dados', icone: 'table' }, caixas.previa), cartaoMapa),
    ),
  );
  desenharResultado();
  desenhar();

  return {
    raiz,
    receber: async (resposta) => { await receber(resposta); desenhar(); },
    async iniciar() {
      await comServidor('Abrindo o Hub…', async () => {
        estado.esquemas = (await api.esquemas()).esquemas;
        const validos = estado.esquemas.filter((e) => !e.erro);
        const inicial = validos.find((e) => e.nome === 'padrao') ?? validos[0];
        if (inicial) {
          usarEsquema(await api.esquema(inicial.nome), true);
          estado.regras = { ...estado.esquema.regras };
        }
        await marcarAbas((await api.arquivos()).arquivos); // depois de recarregar a página, os arquivos continuam lá
        const ruins = estado.esquemas.filter((e) => e.erro).map((e) => e.erro);
        if (estado.esquemas.length === 0) ruins.push('Nenhum esquema em config/schemas. Crie um arquivo .yaml lá.');
        if (ruins.length > 0) falhar(ruins);
      });
    },
    limpar: () =>
      comServidor('Apagando…', async () => {
        await api.limpar();
        Object.assign(estado, { arquivos: [], resultado: null, desatualizado: false });
        avisar('Arquivos e resultado apagados.');
      }),
  };
}
