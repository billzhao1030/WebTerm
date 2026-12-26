'use strict';

// 右边的「文件」栏：一棵跟着当前终端走的目录树，点文件看内容，能改，能新建文件夹，能删除。

const files = $('#files');
const peek = $('#peek');
const tree = el('div', { className: 'tree' });
const crumbs = el('div', { className: 'crumbs' });
tree.setAttribute('role', 'tree');
tree.setAttribute('aria-label', t`文件`);

const places = new Map(); // 终端地址 → { cwd, root, open }，每个终端各看各的
const listings = new Map(); // 文件夹路径 → 服务端给的内容
let place = null; // 正在看的那个
let shown = ''; // 上次画的是什么，没变就不重画，免得打断点击
let peeking = null; // 正在看的文件
let making = false; // 正在给新文件夹起名字，这时先不重画，免得打断

const join = (folder, name) => (folder === '/' ? '' : folder) + '/' + name;
const inside = (path, folder) => path === folder || path.startsWith(folder === '/' ? '/' : `${folder}/`);
const parents = (path) => path.split('/').map((_, i, parts) => parts.slice(0, i + 1).join('/') || '/').slice(0, path === '/' ? 1 : undefined);
const byName = new Intl.Collator('zh-CN', { numeric: true }).compare;

const SORT = {
  name: (a, b) => a.name.startsWith('.') - b.name.startsWith('.'),
  newest: (a, b) => (b.mtime ?? 0) - (a.mtime ?? 0),
  size: (a, b) => (b.size ?? -1) - (a.size ?? -1),
};

function readable(bytes) {
  if (bytes === null) return '';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  const step = bytes ? Math.min(units.length - 1, Math.floor(Math.log2(bytes) / 10)) : 0;
  const value = bytes / 1024 ** step;
  return `${value < 10 && step ? value.toFixed(1) : Math.round(value)} ${units[step]}`;
}

// 名字 → 能放进命令里的写法。控制字符写成 \xNN：不然名字里藏的 Esc 序列能冒充按键，等于替你敲命令
function shellQuote(path) {
  if (/^[\w./+:@%,=-]+$/.test(path)) return path;
  if (!/[\x00-\x1f\x7f-\x9f\ud800-\udfff]/u.test(path)) return `'${path.replaceAll("'", "'\\''")}'`;
  const bytes = [...path].flatMap((char) => {
    const code = char.codePointAt(0);
    return code >= 0xdc80 && code <= 0xdcff ? [code - 0xdc00] : [...new TextEncoder().encode(char)]; // 不是 UTF-8 的字节，服务端就是这样递过来的
  });
  return `$'${bytes.map((byte) => (byte >= 0x20 && byte < 0x7f && byte !== 0x27 && byte !== 0x5c ? String.fromCharCode(byte) : `\\x${byte.toString(16).padStart(2, '0')}`)).join('')}'`;
}

// 在当前目录里面的写相对路径，短一些
function pathFor(path, cwd = place.cwd) {
  if (path === cwd) return '.';
  const short = inside(path, cwd) ? path.slice(cwd === '/' ? 1 : cwd.length + 1) : path;
  return shellQuote(short.startsWith('-') ? `./${short}` : short);
}

// ---------- 跟着终端走 ----------

const activeView = () => dock.activePanel?.view.content;

// 侧栏每次刷新都会叫它：换了终端、cd 了、命令跑完了、每 4 秒
function followFiles() {
  if (!prefs.files) return;
  const view = activeView();
  const cwd = view && (view.cwd || sessions.find((s) => s.name === view.name)?.cwd);
  if (!cwd) {
    place = null;
    return renderFiles();
  }
  if (!places.has(view.name)) places.set(view.name, { cwd: '', root: cwd, open: new Set() });
  place = places.get(view.name);
  if (cwd !== place.cwd) {
    place.cwd = cwd;
    reveal(cwd);
  }
  loadSoon();
}

// 在树里就展开到它；不在就换成以它为根
function reveal(path) {
  if (!inside(path, place.root)) place.root = path;
  for (const folder of parents(path)) if (inside(folder, place.root)) place.open.add(folder);
  place.scrollTo = path;
}

function setRoot(path) {
  for (const folder of parents(place.root)) if (inside(folder, path)) place.open.add(folder); // 往上走时，原来那一支还开着
  place.root = path;
  place.scrollTo = place.cwd;
  loadFiles();
}

// ---------- 取内容 ----------

const isOpen = (path) => path === place.root || place.open.has(path);

// 树上现在看得见的每一行，从上到下
function* visible(path = place.root, level = 1) {
  const listing = listings.get(path);
  if (!listing?.items) return;
  // 你所在的那一支总要看得见，哪怕它是隐藏的，或者这里东西太多没列到它
  const way = path !== place.cwd && inside(place.cwd, path) ? place.cwd.slice(join(path, '').length).split('/')[0] : null;
  const found = listing.items.filter(({ name }) => prefs.dotfiles || name === way || !name.startsWith('.'));
  if (way && !found.some(({ name }) => name === way)) found.push({ name: way, dir: true, link: false, items: null });
  const items = found.sort((a, b) => (prefs.foldersFirst && b.dir - a.dir) || SORT[prefs.sort](a, b) || byName(a.name, b.name));
  for (const item of items) {
    const at = join(path, item.name);
    const open = item.dir && isOpen(at);
    yield { ...item, path: at, level, open, error: open ? listings.get(at)?.error : undefined };
    if (open) yield* visible(at, level + 1);
  }
  if (listing.more) yield { note: t`还有 ${listing.more} 项没列出来`, path: join(path, ''), level };
}

let loading = null, again = false, loadTimer;
function loadSoon() {
  clearTimeout(loadTimer);
  loadTimer = setTimeout(loadFiles, 80);
}

// 取完、画好才算完。正在取的时候又叫它，就在后面再取一遍
function loadFiles() {
  again = true;
  loading ??= (async () => {
    while (again) {
      again = false;
      if (place) await fetchListings();
      renderFiles();
    }
  })().finally(() => { loading = null; });
  return loading;
}

async function fetchListings() {
  try {
    // 刚展开的文件夹里可能还有开着的，一层层问下去，问到没有新的为止
    const asked = new Set();
    while (place && asked.size <= 1500) {
      const wanted = [place.root, ...[...visible()].filter(({ open }) => open).map(({ path }) => path)].filter((path) => !asked.has(path)).slice(0, 300);
      if (!wanted.length) break;
      wanted.forEach((path) => asked.add(path));
      for (const [path, listing] of Object.entries(await api('POST', '/api/dirs', { paths: wanted }))) listings.set(path, listing);
    }
  } catch { /* 断线了，重连后侧栏刷新时会再来 */ }
}

// ---------- 画 ----------

function renderFiles() {
  if (making) return;
  const list = place ? [...visible()] : [];
  const problem = !place ? t`打开一个终端，这里就显示它所在的文件夹。` : listings.get(place.root)?.error ?? (listings.has(place.root) && !list.length ? t`这个文件夹是空的` : '');
  const seen = prefs.sort === 'newest' ? list : list.map(({ mtime, ...rest }) => rest); // 只有时间变了，又看不见，就别重画
  const next = JSON.stringify([place?.root, place?.cwd, seen, problem, peeking, prefs.dotfiles, prefs.sort, canEnter()]);
  if (next !== shown) {
    shown = next;
    const focused = tree.contains(document.activeElement) ? document.activeElement.closest('.node') : null;
    const at = [...tree.children].indexOf(focused);
    tree.replaceChildren(...list.map(createNode), ...(problem ? [el('p', { className: 'hint', textContent: problem })] : []));
    if (focused) (nodeAt(focused.dataset.path) ?? tree.children[Math.min(at, list.length - 1)])?.focus({ preventScroll: true }); // 它没了就轮到下一个
    renderCrumbs();
  }
  if (place?.scrollTo) {
    const target = nodeAt(place.scrollTo);
    if (target || place.scrollTo === place.root) place.scrollTo = null;
    target?.scrollIntoView({ block: 'nearest' });
  }
}

const nodeAt = (path) => [...tree.children].find((node) => node.dataset.path === path);

function renderCrumbs() {
  const home = place?.root.match(/^\/home\/[^/]+/)?.[0];
  const steps = place ? parents(place.root).filter((path) => !home || path.length >= home.length) : [];
  crumbs.replaceChildren(...steps.map((path) => {
    const button = el('button', { textContent: path === home ? '~' : path.split('/').at(-1) || '/', title: path, onclick: () => setRoot(path) });
    button.dataset.path = path;
    return button;
  }));
  crumbs.scrollLeft = crumbs.scrollWidth;
}

const canEnter = () => activeView()?.mode === 'idle';

function createNode({ note, name, path, level, dir, link, open, items, size, mtime, error }) {
  const node = el('div', { className: 'node', tabIndex: -1 });
  node.style.setProperty('--level', level);
  node.dataset.path = path;
  if (note) {
    node.classList.add('note');
    node.append(note);
    return node;
  }
  node.setAttribute('role', 'treeitem');
  node.setAttribute('aria-level', level);
  if (dir) node.setAttribute('aria-expanded', open);
  node.classList.toggle('dir', dir);
  node.classList.toggle('dot', name.startsWith('.'));
  node.classList.toggle('here', path === place.cwd);
  node.classList.toggle('peeking', path === peeking);
  const count = items && items[0] + (prefs.dotfiles ? items[1] : 0);
  const about = error ?? (dir ? (items ? (count >= 1000 ? '999+' : count ? t`${count} 项` : t`空`) : '') : prefs.sort === 'newest' && mtime ? new Date(mtime * 1000).toLocaleString(document.documentElement.lang, { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false }) : readable(size));
  const act = (label, title, run) => el('button', { textContent: label, title, tabIndex: -1, onclick: (event) => { event.stopPropagation(); run(); } });
  node.title = [path, link && t`这是一个链接`].filter(Boolean).join('\n');
  node.append(icon(dir ? (open ? 'down' : 'next') : 'none'), icon(dir ? 'folder' : 'file'),
    el('span', { className: 'name', textContent: name }), el('span', { className: 'about', textContent: about }),
    el('span', { className: 'acts' },
      ...(dir && canEnter() && path !== place.cwd ? [act(t`进入`, t`在终端里 cd 到这里`, () => enter(path))] : []),
      act(t`填入`, t`把路径填进终端的输入框`, () => insert(path)),
      el('button', { className: 'more', title: t`更多`, tabIndex: -1, onclick: (event) => { event.stopPropagation(); showNodeMenu(path, dir, event.clientX, event.clientY); } }, icon('more'))));
  node.oncontextmenu = (event) => { event.preventDefault(); showNodeMenu(path, dir, event.clientX, event.clientY); };
  node.onclick = () => { node.focus(); if (dir) toggle(path); else openFile(path); };
  return node;
}

function toggle(path) {
  if (place.open.delete(path)) return renderFiles();
  place.open.add(path);
  renderFiles(); // 箭头先转过来，内容随后到
  loadFiles();
}

// 依赖和缓存这类文件夹一展开就是几千个，要看就自己点
const BULKY = new Set(['node_modules', '__pycache__', 'venv', 'site-packages']); // 点开头的也不自动展开

function expandMore() {
  if (!place) return;
  const closed = [...visible()].filter(({ dir, open, link, name, items }) => dir && !open && !link && !name.startsWith('.') && !BULKY.has(name) && items && items[0] + items[1]);
  const small = closed.filter(({ items }) => items[0] + items[1] <= 200).slice(0, 200);
  if (!small.length) return toast(closed.length ? t`剩下的文件夹里东西太多，点名字单独展开` : t`已经全部展开了`);
  small.forEach(({ path }) => place.open.add(path));
  loadFiles();
}

function collapseAll() {
  if (!place) return;
  place.open.clear();
  renderFiles();
}

// ---------- 交给终端 ----------

function enter(path) {
  if (!canEnter()) return toast(t`终端里有程序在跑，等它结束再进`);
  activeView().run(`cd ${pathFor(path)}`);
  focusActive();
}

function insert(paths, view = activeView()) {
  if (!view?.term) return;
  const text = [paths].flat().map((path) => pathFor(path, cwdOf(view))).join(' ');
  if (view.mode === 'idle') view.composer.insert(text);
  else view.term.paste(`${text} `); // 正在跑的程序，比如 Claude Code，像粘贴一样给它
  focusActive();
}

// ---------- 下载、新建文件夹和删除 ----------

// 用表单要，浏览器自己存，多大的文件都不经过网页的内存。成了的话隐藏框里什么都不会出现，出现了就是没成
function download(path, dir) {
  const form = el('form', { method: 'post', action: '/api/download', target: 'download', hidden: true }, el('input', { name: 'path', value: JSON.stringify(path) }));
  $('#download').onload = () => toast(t`下载不了：没有权限，或者已经不在了`, { ms: 6000 });
  document.body.append(form);
  form.submit();
  form.remove();
  if (dir) toast(t`正在打包「${path.split('/').at(-1)}」，边打包边下载`, { ms: 4000 });
}

function showNodeMenu(path, dir, x, y) {
  nodeAt(path)?.focus({ preventScroll: true });
  showMenu(x, y, [
    dir && canEnter() && path !== place.cwd && ['enter', t`进入`, () => enter(path)],
    ['insert', t`把路径填进终端`, () => insert(path)],
    ['copy', t`复制路径`, () => copyText(path)],
    ['download', dir ? t`打包下载` : t`下载`, () => download(path, dir)],
    dir && ['mkdir', t`在里面新建文件夹`, () => makeFolder(path)],
    ['trash', t`删除`, () => trash(path), 'danger'],
  ]);
}

// 在树里要建的地方出现一个输入框。回车或点别处就建，Esc 放弃
async function makeFolder(folder) {
  if (making || !place) return;
  const input = el('input', { type: 'text', className: 'rename', placeholder: t`新文件夹的名字`, maxLength: 200, spellcheck: false, autocapitalize: 'off' });
  const row = el('div', { className: 'node dir' }, icon('none'), icon('folder'), input);
  if (!inside(folder, place.root)) place.root = folder;
  for (const path of parents(folder)) if (inside(path, place.root)) place.open.add(path);
  await loadFiles();
  if (making || !place) return;
  const parent = nodeAt(folder);
  row.style.setProperty('--level', parent ? Number(parent.style.getPropertyValue('--level')) + 1 : 1);
  if (parent) parent.after(row);
  else tree.prepend(row);
  making = true;
  let busy = false;
  const done = (path) => {
    busy = true;
    making = false;
    row.remove();
    shown = '';
    if (place && path) place.scrollTo = path;
    return loadFiles().then(() => { if (path) nodeAt(path)?.focus({ preventScroll: true }); });
  };
  const finish = async (save) => {
    if (busy) return;
    const name = input.value.trim();
    if (!save || !name) return done();
    busy = true;
    try {
      const { path } = await api('POST', '/api/mkdir', { dir: folder, name });
      await done(path);
      if (name.startsWith('.') && !prefs.dotfiles) toast(t`建好了。名字以点开头，点右上角的眼睛才看得见`, { ms: 5000 });
    } catch (error) {
      toastError(error);
      busy = false;
      if (document.activeElement !== input) done(); // 还在输入框里就让人接着改
    }
  };
  input.onkeydown = (event) => {
    event.stopPropagation();
    if (event.isComposing || event.keyCode === 229) return;
    if (event.key === 'Enter') finish(true);
    if (event.key === 'Escape') finish(false);
  };
  input.onblur = () => finish(true);
  input.focus();
  row.scrollIntoView({ block: 'nearest' });
}

// 先问一句，焦点在「取消」上，手快按了回车也不会删。删了是挪进系统的回收站，还能撤销
async function trash(path) {
  if (inside(place.cwd, path)) return toast(t`终端正在这个文件夹里，先 cd 到别处再删`, { ms: 5000 });
  const name = path.split('/').at(-1);
  const folder = nodeAt(path)?.classList.contains('dir');
  const question = folder ? [t`删除文件夹「${name}」？`, t`里面的东西也一起删，会移到系统的回收站。`] : [t`删除「${name}」？`, t`会移到系统的回收站。`];
  if (prefs.confirmDelete && await ask(...question, [['end', t`删除`, 'danger'], ['cancel', t`取消`]]) !== 'end') return;
  try {
    const { kept } = await api('POST', '/api/trash', { path });
    if (peeking && inside(peeking, path)) hideFile();
    const undo = () => api('POST', '/api/restore', { kept }).catch(toastError).finally(loadFiles);
    toast(t`「${name}」移到了回收站`, { button: t`撤销`, onClick: undo, ms: 8000 });
  } catch (error) {
    toastError(error);
  }
  loadFiles();
}

// ---------- 看文件 ----------

async function openFile(path) {
  if (!await leaveDraft()) return;
  peeking = path;
  renderFiles();
  let file;
  try {
    file = await api('POST', '/api/file', { path });
  } catch (error) {
    file = { kind: 'error', text: error.message };
  }
  if (peeking === path && !draft) showFile(path, file); // 等的时候可能又点了别的
}

const aboutFile = (file) => file.kind === 'error' ? '' : [readable(file.size), file.mtime && new Date(file.mtime * 1000).toLocaleString(document.documentElement.lang, { dateStyle: 'medium', timeStyle: 'short' })].filter(Boolean).join(' · ');
const numberLines = (text) => text.replace(/\n$/, '').split('\n').map((_, i) => i + 1).join('\n');

function showFile(path, file) {
  const name = path.split('/').at(-1);
  const body = el('div', { className: 'body', tabIndex: -1 });
  if (file.kind === 'text') {
    body.append(el('pre', { className: 'numbers', textContent: numberLines(file.text) }), el('pre', { className: 'text', textContent: file.text || t`（空文件）` }));
    body.querySelector('.numbers').setAttribute('aria-hidden', true);
  } else if (file.kind === 'image') {
    body.classList.add('picture');
    body.append(el('img', { src: `data:${file.mime};base64,${file.data}`, alt: name }));
  } else body.append(el('p', { className: 'hint', textContent: file.kind === 'error' ? file.text : t`这个文件不是文字或图片，这里看不了。` }));
  peek.replaceChildren(
    el('header', {}, el('b', { textContent: name, title: path }), el('span', { className: 'about', textContent: aboutFile(file) }),
      ...(file.version ? [el('button', { className: 'edit', textContent: t`编辑`, onclick: () => editFile(path, file) })] : []),
      el('button', { textContent: t`填入`, title: t`把路径填进终端的输入框`, onclick: () => insert(path) }),
      el('button', { textContent: t`复制路径`, onclick: () => copyText(path) }),
      ...(file.kind === 'error' ? [] : [el('button', { textContent: t`下载`, onclick: () => download(path) })]),
      el('button', { className: 'plain', title: t`关闭 Esc`, onclick: () => closeFile() }, icon('close'))),
    body, ...(file.cut ? [el('p', { className: 'hint', textContent: t`文件太大，只显示了前 512 KB。` })] : []));
  peek.hidden = false;
}

function hideFile() {
  draft = peeking = null;
  peek.hidden = true;
  peek.replaceChildren();
  renderFiles();
}
const closeFile = async () => { if (await leaveDraft()) hideFile(); };

// ---------- 改文件 ----------

let draft = null; // 正在改的：{ path, name, file, input, saving }
const dirty = () => Boolean(draft) && draft.input.value !== draft.file.text;
window.addEventListener('beforeunload', (event) => { if (dirty()) event.preventDefault(); });

function editFile(path, file) {
  file.text = file.text.replace(/\r\n/g, '\n'); // 存的时候服务器会换回去
  const scroll = peek.querySelector('.body').scrollTop;
  const numbers = el('pre', { className: 'numbers' });
  const mirror = el('pre', { className: 'text' }); // 看不见，只用来把输入框撑到和内容一样大
  const input = el('textarea', { value: file.text, spellcheck: false, autocapitalize: 'off', wrap: 'off' });
  input.setAttribute('aria-label', path);
  const name = el('b', { title: path });
  const about = el('span', { className: 'about' });
  const save = el('button', { className: 'save', textContent: t`存`, title: isMac ? '⌘S' : 'Ctrl+S', onclick: () => saveDraft() });
  draft = { path, name: path.split('/').at(-1), file, input };
  const refresh = draft.refresh = () => {
    mirror.textContent = `${input.value}\n`;
    const lines = numberLines(`${input.value} `);
    if (numbers.textContent !== lines) numbers.textContent = lines;
    name.textContent = `${dirty() ? '● ' : ''}${path.split('/').at(-1)}`;
    about.textContent = aboutFile(file);
    save.disabled = !dirty();
  };
  const step = file.text.match(/^(\t| {2,8})(?=\S)/m)?.[1] ?? (/^makefile$/i.test(draft.name) ? '\t' : '    ');
  input.oninput = refresh;
  input.onkeydown = (event) => {
    if (event.isComposing || event.keyCode === 229) return;
    const plain = !event.ctrlKey && !event.metaKey && !event.altKey && !event.shiftKey;
    let typed;
    if ((event.ctrlKey || event.metaKey) && event.code === 'KeyS') saveDraft();
    else if (plain && event.key === 'Tab') typed = step;
    else if (plain && event.key === 'Enter') typed = `\n${input.value.slice(0, input.selectionStart).match(/[^\S\n]*(?=[^\n]*$)/)?.[0] ?? ''}`; // 和上一行对齐
    else return;
    event.preventDefault();
    if (typed) document.execCommand('insertText', false, typed); // 这样 Ctrl+Z 还能退回去
  };
  const body = el('div', { className: 'body' }, numbers, el('div', { className: 'editor' }, mirror, input));
  peek.replaceChildren(el('header', {}, name, about, save,
    el('button', { className: 'done', textContent: t`完成`, onclick: async () => { if (await leaveDraft()) openFile(path); } }),
    el('button', { className: 'plain', title: t`关闭 Esc`, onclick: () => closeFile() }, icon('close'))), body);
  refresh();
  input.setSelectionRange(0, 0);
  input.focus({ preventScroll: true });
  body.scrollTop = scroll;
}

async function saveDraft() {
  if (!draft || draft.saving) return false;
  const { path, file, input, name, refresh } = draft;
  const text = input.value;
  draft.saving = true;
  try {
    Object.assign(file, await api('POST', '/api/save', { path, text, version: file.version }), { text });
    refresh();
    toast(t`存好了`);
    loadFiles();
    return true;
  } catch (error) {
    if (error.status !== 412) { toastError(error); return false; }
  } finally {
    if (draft) draft.saving = false;
  }
  const answer = await ask(t`「${name}」在别处改过了`, t`你打开它以后，别的程序又改了它。`, [['mine', t`用我的盖掉`, 'danger'], ['theirs', t`看新的，不要我的`], ['cancel', t`取消`]]);
  if (answer === 'cancel') return false;
  if (answer === 'theirs') {
    draft = null;
    openFile(path);
    return false;
  }
  try {
    const { version } = await api('POST', '/api/file', { path });
    file.version = version ?? '';
  } catch (error) {
    toastError(error);
    return false;
  }
  return saveDraft();
}

// 要离开正在改的文件了。返回 false 就是先别走
async function leaveDraft() {
  if (dirty()) {
    const answer = await ask(t`「${draft.name}」还没存`, t`不存的话，刚才改的就没了。`, [['save', t`存`], ['drop', t`不要了`, 'danger'], ['cancel', t`取消`]]);
    if (answer === 'cancel' || (answer === 'save' && !await saveDraft())) return false;
  }
  draft = null;
  return true;
}

// ---------- 开关和接线 ----------

function setFiles(open) {
  if (!open && dirty()) return leaveDraft().then((leave) => { if (leave) setFiles(false); });
  prefs.files = open;
  savePrefs();
  files.hidden = !open;
  $('#files-btn').setAttribute('aria-pressed', open);
  if (open) followFiles();
  else hideFile();
}

function moveTo(step) {
  const nodes = [...tree.querySelectorAll('.dir, [role=treeitem]')];
  const at = nodes.indexOf(document.activeElement);
  nodes[Math.min(nodes.length - 1, Math.max(0, at + step))]?.focus();
}

tree.onkeydown = (event) => {
  const node = event.target.closest('[role=treeitem]');
  if (!node || event.target !== node || event.ctrlKey || event.altKey || event.metaKey) return;
  const { path } = node.dataset;
  const [dir, open] = [node.classList.contains('dir'), node.getAttribute('aria-expanded') === 'true'];
  const keys = {
    ArrowDown: () => moveTo(1),
    ArrowUp: () => moveTo(-1),
    ArrowRight: () => { if (dir && !open) toggle(path); else moveTo(1); },
    ArrowLeft: () => { if (dir && open) toggle(path); else nodeAt(path.slice(0, path.lastIndexOf('/')))?.focus(); },
    Enter: () => node.click(),
    ' ': () => node.click(),
    Delete: () => trash(path),
  };
  if (!Object.hasOwn(keys, event.key)) return;
  event.preventDefault();
  keys[event.key]();
};
files.addEventListener('keydown', (event) => {
  if (event.key !== 'Escape') return;
  event.preventDefault();
  if (peeking) closeFile();
  else focusActive();
});

const tool = (name, title, onclick) => el('button', { title, onclick }, icon(name));
const hiddenButton = tool('eye', '', () => setPrefs({ dotfiles: !prefs.dotfiles }));
function showHidden() {
  hiddenButton.title = prefs.dotfiles ? t`不显示点开头的隐藏文件` : t`显示点开头的隐藏文件`;
  hiddenButton.replaceChildren(icon(prefs.dotfiles ? 'eye' : 'eyeOff'));
  hiddenButton.setAttribute('aria-pressed', prefs.dotfiles);
}
files.append(
  el('header', {}, el('b', { textContent: t`文件` }), tool('upload', t`上传文件到终端所在的文件夹`, () => pickFiles()),
    tool('newFolder', t`在终端所在的文件夹里新建文件夹`, () => { if (place) makeFolder(place.cwd); }),
    tool('target', t`回到终端现在的文件夹`, () => { if (place) { place.root = place.cwd; loadFiles(); } }),
    tool('unfold', t`全部再展开一层`, expandMore), tool('fold', t`全部收起`, collapseAll), hiddenButton,
    tool('close', t`关掉这一栏`, () => { setFiles(false); focusActive(); })),
  crumbs, tree);
showHidden();

// 拖左边的边调宽窄
$('#files-edge').onpointerdown = (event) => {
  const edge = event.target;
  edge.setPointerCapture(event.pointerId);
  edge.onpointermove = ({ clientX }) => {
    prefs.filesWidth = Math.min(640, Math.max(220, innerWidth - clientX));
    document.documentElement.style.setProperty('--files', `${prefs.filesWidth}px`);
  };
  edge.onpointerup = () => { edge.onpointermove = edge.onpointerup = null; savePrefs(); };
};

$('#files-btn').prepend(icon('folder'));
$('#files-btn').onclick = () => { setDrawer(false); setFiles(!prefs.files); focusActive(); };
