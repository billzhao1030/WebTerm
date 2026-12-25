'use strict';

// 常用命令。存在服务器上，所有设备共用。点一条只是填进去，不替你按回车。

let snippets = []; // [{ name, command }]，名字可以空着

async function loadSnippets() {
  const saved = await api('GET', '/api/snippets');
  snippets = (saved?.items ?? []).filter(({ command }) => typeof command === 'string');
}
const saveSnippets = () => api('PUT', '/api/snippets', { items: snippets.filter(({ command }) => command.trim()) }).catch(toastError);

async function addSnippet(command) {
  try {
    await loadSnippets(); // 别的设备可能刚加过
  } catch (error) {
    return toastError(error);
  }
  if (snippets.some((snippet) => snippet.command === command)) return toast(t`常用命令里已经有它了`);
  snippets.push({ name: '', command });
  await saveSnippets();
  toast(t`存进常用命令了`, { button: t`起个名字`, onClick: () => openSettings('snippets'), ms: 5000 });
}

// 正在用的终端。眼前是白板或监控，就是刚才用的那个
let lastTerm = null;
const termInUse = () => [activeView(), lastTerm, ...views()].find((view) => view?.term && views().includes(view));

function fillTerminal(view, text) {
  if (view.mode !== 'idle') view.term.paste(text); // 你自己的 tmux，或者正在跑的程序
  else if (view.composer.input.value.trim()) view.composer.insert(text);
  else view.composer.set(text);
  view.focus();
}

function useSnippet(command) {
  const view = activeView();
  if (!view?.term) return toast(t`先点一个终端`);
  fillTerminal(view, command);
}

async function openSnippets(x, y) {
  try {
    await loadSnippets();
  } catch (error) {
    return toastError(error);
  }
  const view = activeView();
  const typed = view?.mode === 'idle' ? view.composer.input.value.trim() : '';
  showMenu(x, y, [
    ...snippets.map(({ name, command }) => ['snippet', name || command, () => useSnippet(command), 'snippet', name ? command : '']),
    typed && ['keep', t`把输入框里的存下来`, () => addSnippet(typed)],
    ['manage', snippets.length ? t`管理常用命令…` : t`还没有常用命令，加一条…`, () => openSettings('snippets')],
  ]);
}

function snippetsPage() {
  const redraw = () => { saveSnippets(); renderSettings(); };
  const rows = snippets.map((snippet, i) => {
    const name = el('input', { type: 'text', value: snippet.name ?? '', placeholder: t`名字，可以不填`, spellcheck: false, onchange: () => { snippet.name = name.value.trim(); saveSnippets(); } });
    const command = el('textarea', { value: snippet.command, rows: Math.min(8, snippet.command.split('\n').length), placeholder: t`命令`, spellcheck: false, autocapitalize: 'off',
      onchange: () => { snippet.command = command.value.trim(); saveSnippets(); } });
    return el('div', { className: 'snippet-row' }, name, command,
      el('button', { className: 'plain', title: t`往上挪`, disabled: !i, onclick: () => { snippets.splice(i - 1, 0, ...snippets.splice(i, 1)); redraw(); } }, icon('up')),
      el('button', { className: 'plain', title: t`删除`, onclick: () => { snippets.splice(i, 1); redraw(); } }, icon('close')));
  });
  return [
    el('p', { className: 'hint', textContent: t`点终端右上角的星星，或者按 ${chordLabel(keyFor('snippets')) || '★'}，选一条就填进去，回车才运行。卡片上的星星能把那条命令存进来。所有设备共用。` }),
    ...rows,
    el('button', { id: 'add-snippet', textContent: t`加一条`, onclick: () => { snippets.push({ name: '', command: '' }); renderSettings(); settingsDialog.querySelector('.snippet-row:last-of-type textarea').focus(); } }),
  ];
}
