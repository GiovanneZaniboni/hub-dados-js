import { api } from './api.js';
import { botao, dialogo, h, icone, trocar } from './dom.js';

/**
 * Edição rápida dos sinônimos. `aoAplicar(esquema, salvo)` recebe o esquema já validado pelo servidor;
 * `salvo` diz se foi gravado no YAML ou se vale só para esta execução.
 */
export function editarSinonimos(esquema, aoAplicar) {
  const rascunho = new Map(esquema.colunas.map((c) => [c.nome, [...c.sinonimos]]));

  dialogo(`Sinônimos do esquema "${esquema.nome}"`, (fechar) => {
    const erro = h('p', { class: 'dialog-error', attrs: { role: 'alert' } });
    const pendentes = [];

    const linha = (coluna) => {
      const lista = rascunho.get(coluna.nome);
      const tags = h('div', { class: 'synonym-tags' });
      const campo = h('input', {
        attrs: { type: 'text', maxlength: 255, autocomplete: 'off', placeholder: 'Novo sinônimo e Enter', 'aria-label': `Novo sinônimo de ${coluna.nome}` },
        on: {
          keydown: (ev) => {
            if (ev.key !== 'Enter') return;
            ev.preventDefault();
            adicionar();
            campo.focus();
          },
        },
      });
      const adicionar = () => {
        const valor = campo.value.trim();
        campo.value = '';
        if (valor && !lista.includes(valor)) lista.push(valor);
        desenhar();
      };
      const desenhar = () =>
        trocar(
          tags,
          lista.map((s) =>
            h('span', { class: 'tag-edit' }, s, botao('', '✕', () => { lista.splice(lista.indexOf(s), 1); desenhar(); campo.focus(); }, { 'aria-label': `Remover ${s} de ${coluna.nome}` })),
          ),
          campo,
        );
      pendentes.push(adicionar); // texto digitado sem Enter também conta ao aplicar
      desenhar();
      return h('li', { class: 'synonym-row' }, h('header', {}, h('strong', { text: coluna.nome }), h('span', { class: 'tag', text: coluna.tipo })), tags);
    };

    const aplicar = async (salvar) => {
      pendentes.forEach((f) => f());
      const mudou = Object.fromEntries(esquema.colunas.map((c) => [c.nome, rascunho.get(c.nome)]));
      erro.textContent = '';
      try {
        const novo = await (salvar ? api.salvarSinonimos : api.validarSinonimos)(esquema.nome, mudou);
        fechar();
        aoAplicar(novo, salvar);
      } catch (e) {
        erro.textContent = e.message;
      }
    };

    return [
      h('p', { class: 'hint', text: 'Maiúsculas, acentos, espaços e pontuação não fazem diferença. Um sinônimo só pode pertencer a uma coluna.' }),
      h('ul', { class: 'dialog-scroll' }, esquema.colunas.map(linha)),
      erro,
      h(
        'div',
        { class: 'dialog-actions' },
        botao('btn', 'Cancelar', fechar),
        botao('btn', 'Usar só agora', () => aplicar(false), { title: 'Vale até trocar de esquema ou recarregar a página' }),
        botao('btn btn-primary', [icone('check', 16), 'Salvar no esquema'], () => aplicar(true), { title: 'Grava no arquivo YAML' }),
      ),
    ];
  });
}
