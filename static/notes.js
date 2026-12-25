'use strict';

// 白板：先在这里把命令、想法写好，再填进终端。左边一列，右边写字，边写边存在服务器上，所有设备共用。
// 每条带一个 rev。两台设备同时改了同一条，后存的那台会收到 412，这时两份都留下，见 keepBoth。

const NOTES = 'notes:'; // 和 MONITOR 一样，不会和终端重名
const DELETED = '\0'; // 选中的是「最近删除」，不是哪个文件夹
const SAVE_AFTER = 600;
const RETRY_AFTER = 5000;
const REFRESH_EVERY = 10000; // 只在看得见的时候问，没变就只回一行

const notes = new Map(); // id → { id, text, folder, pinned, deleted, created, updated, rev, dirty, saving, failed }
let notesMark = '';
let writes = 0; // 每次开始存、存完都加一：中间拿到的列表可能是旧的，不能用
let notesView = null;

const now = () => Date.now() / 1000;
const isBlank = (note) => !note.rev && !note.saving && !note.text.trim(); // 新开的、还没写字，不用存
const linesOf = ({ text }) => text.split('\n').map((line) => line.trim()).filter(Boolean);
const titleOf = (note) => linesOf(note)[0]?.replace(/^#+\s+/, '') || t`新白板`;
const foldersOf = () => [...new Set([...notes.values()].filter((note) => note.folder && !note.deleted).map(({ folder }) => folder))].sort((a, b) => a.localeCompare(b, LANG));

function addNote(text = '', folder = '') {
  const id = [...crypto.getRandomValues(new Uint8Array(8))].map((byte) => byte.toString(16).padStart(2, '0')).join('');
  const note = { id, text, folder, pinned: false, deleted: null, created: now(), updated: now(), rev: 0, dirty: true };
  notes.set(id, note);
  return note;
}

function changeNote(note, change, wait = 0) {
  Object.assign(note, change, { dirty: true });
  if ('text' in change) note.updated = now();
  clearTimeout(note.timer);
  if (wait) note.timer = setTimeout(saveNote, wait, note);
  else saveNote(note);
  notesView?.render();
}

const bodyOf = ({ text, folder, pinned, deleted, rev }) => ({ text, folder, pinned, deleted: Boolean(deleted), rev });

async function saveNote(note) {
  clearTimeout(note.timer);
  if (note.saving || !note.dirty || isBlank(note)) return;
  note.saving = true;
  note.dirty = false;
  writes++;
  let refused = false;
  try {
    const { rev, updated, deleted, was, mark } = await api('PUT', `/api/notes/${note.id}`, bodyOf(note));
    note.rev = rev;
    if (!note.dirty) Object.assign(note, { updated, deleted }); // 存的这会儿又改了，就以眼前的为准
    if (was === notesMark) notesMark = mark; // 中间没有别人改过，不用为了自己这次再拿一遍
    note.failed = '';
  } catch (error) {
    note.dirty = true;
    refused = error.status === 400 || error.status === 413; // 太长，再试也一样，等改了再说
    try {
      if (error.status !== 412) throw error;
      await keepBoth(note);
      note.failed = '';
    } catch ({ message }) {
      note.failed = message;
    }
  }
  note.saving = false;
  writes++;
  if (note.dirty && !refused) note.timer = setTimeout(saveNote, note.failed ? RETRY_AFTER : SAVE_AFTER, note);
  notesView?.render();
}

// 别的设备先改了：这条换成它的，我写的另存一条
async function keepBoth(note) {
  const theirs = (await api('GET', '/api/notes')).notes.find(({ id }) => id === note.id);
  if (!theirs) { // 那边已经彻底删掉了，我还在写，就当新的存
    note.rev = 0;
    return;
  }
  const mine = theirs.text !== note.text && addNote(note.text, note.folder);
  Object.assign(note, theirs, { dirty: false });
  if (!mine) return;
  if (notesView?.note === note) notesView.follow(mine);
  saveNote(mine);
  toast(t`别的设备也改了这条，两份都留着`, { ms: 6000 });
}

async function loadNotes() {
  const before = writes;
  const got = await api('GET', `/api/notes?mark=${notesMark}`);
  if (before !== writes || !got.notes || [...notes.values()].some(({ saving }) => saving)) return;
  notesMark = got.mark;
  const kept = new Set(got.notes.map(({ id }) => id));
  for (const theirs of got.notes) {
    const mine = notes.get(theirs.id);
    if (!mine) notes.set(theirs.id, theirs);
    else if (!mine.dirty && mine.rev !== theirs.rev) Object.assign(mine, theirs);
  }
  for (const note of notes.values()) if (note.rev && !note.dirty && !kept.has(note.id)) notes.delete(note.id);
}

window.addEventListener('pagehide', () => {
  for (const note of notes.values()) {
    if ((note.dirty || note.saving) && !isBlank(note)) fetch(`/api/notes/${note.id}`, { method: 'PUT', body: JSON.stringify(bodyOf(note)), keepalive: true }).catch(() => {});
  }
});
window.addEventListener('beforeunload', (event) => { if ([...notes.values()].some(({ failed }) => failed)) event.preventDefault(); });

function askText(title, value = '') {
  return new Promise((resolve) => {
    const input = el('input', { type: 'text', className: 'rename', value, maxLength: 60, spellcheck: false });
    const form = el('form', { method: 'dialog' }, el('h2', { textContent: title }), input, el('div', {}, el('button', { textContent: t`好`, value: 'ok' }), el('button', { textContent: t`取消`, value: 'cancel', type: 'button', onclick: () => dialog.close('') })));
    const dialog = el('dialog', { className: 'ask' }, form);
    dialog.onclose = () => { dialog.remove(); resolve(dialog.returnValue === 'ok' ? input.value.trim().replace(/\s+/g, ' ') : ''); };
    document.body.append(dialog);
    dialog.showModal();
    input.select();
  });
}

function noteTime(seconds) {
  const date = new Date(seconds * 1000);
  const locale = LANG === 'zh' ? 'zh-CN' : 'en-GB';
  if (date.toDateString() === new Date().toDateString()) return date.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' });
  return date.toLocaleDateString(locale, { year: date.getFullYear() === new Date().getFullYear() ? undefined : 'numeric', month: 'short', day: 'numeric' });
}

class NotesView {
  constructor() {
    this.name = NOTES;
    this.label = this.tabTitle = t`白板`;
    this.note = null;
    this.folder = ''; // '' 是全部
    this.rows = new Map();
    this.element = el('div', { className: 'notes' });
    this.build();
  }

  build() {
    const button = (name, title, onclick) => el('button', { className: 'plain', title, onclick }, icon(name));
    const under = (run) => ({ currentTarget }) => { const { left, bottom } = currentTarget.getBoundingClientRect(); run(left, bottom + 4); };
    this.where = el('button', { className: 'where', onclick: under((x, y) => this.showFolders(x, y)) });
    this.query = el('input', { type: 'search', placeholder: t`搜索白板`, spellcheck: false, oninput: () => this.render() });
    this.query.onkeydown = (event) => {
      if (event.isComposing || event.key !== 'Escape') return;
      this.query.value = '';
      this.render();
      this.input.focus();
    };
    this.list = el('div', { className: 'list', role: 'listbox' });
    this.about = el('span', { className: 'about' });
    this.fillButton = el('button', { className: 'fill', onclick: () => this.fill() });
    this.fillButton.onpointerdown = (event) => event.preventDefault(); // 选中的还选着
    this.pin = button('pin', '', () => changeNote(this.note, { pinned: !this.note.pinned }));
    this.tools = el('div', { className: 'tools' }, this.pin, button('folder', t`移到文件夹`, under((x, y) => this.showMove(this.note, x, y))),
      button('copy', t`复制全部`, () => copyText(this.note.text)), button('trash', t`删除`, () => this.remove(this.note)));
    this.old = el('div', { className: 'tools' }, el('button', { textContent: t`恢复`, onclick: () => this.restore(this.note) }), el('button', { textContent: t`彻底删除`, onclick: () => this.purge([this.note]) }));
    this.input = el('textarea', { placeholder: t`先在这里写好，再填进终端`, spellcheck: false, autocapitalize: 'off', autocomplete: 'off' });
    this.input.setAttribute('autocorrect', 'off');
    this.input.oninput = () => changeNote(this.note, { text: this.input.value }, SAVE_AFTER);
    this.input.onblur = () => { if (this.note) saveNote(this.note); };
    this.input.onkeydown = (event) => {
      if (event.isComposing || event.keyCode === 229) return;
      if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) this.fill();
      else if (event.key === 'Tab' && !event.shiftKey && !event.ctrlKey && !event.altKey) document.execCommand('insertText', false, '\t');
      else return;
      event.preventDefault();
    };
    this.onSelect = () => { if (document.activeElement === this.input) this.showFill(); };
    this.onBack = () => { if (!document.hidden) this.load(); };
    this.page = el('section', { className: 'page' }, el('header', {}, el('button', { className: 'plain back', title: t`白板列表`, onclick: () => this.showPage(false) }, icon('back')), this.about, this.tools, this.old), this.input, el('footer', {}, this.fillButton));
    this.element.append(el('section', { className: 'side' }, el('header', {}, this.where, button('note', t`新建白板`, () => this.create())), this.query, this.list), this.page);
  }

  init({ api: panelApi, params }) {
    this.panel = panelApi;
    this.wanted = params?.note; // 上次开着的那条
    notesView = this;
    document.addEventListener('selectionchange', this.onSelect);
    document.addEventListener('visibilitychange', this.onBack);
    this.timer = setInterval(() => this.load(), REFRESH_EVERY);
    this.render();
    this.load();
  }

  async load() {
    if (this.loaded && (document.hidden || !this.panel.isVisible)) return;
    try {
      await loadNotes();
    } catch (error) {
      if (!this.loaded) toastError(error);
      return;
    }
    if (notesView !== this) return;
    if (!this.loaded) {
      this.loaded = true;
      if (!this.note) {
        const first = this.shown()[0];
        if (first) this.open(notes.get(this.wanted) ?? first, false);
        else this.create();
      }
      this.showPage(true);
      this.focus(); // 刚才还没有东西可以停
    }
    this.render();
  }

  // ---------- 列表 ----------

  shown() {
    const words = this.query.value.trim().toLowerCase();
    return [...notes.values()]
      .filter((note) => (this.folder === DELETED ? note.deleted : !note.deleted && (words || !this.folder || note.folder === this.folder)) && note.text.toLowerCase().includes(words))
      .sort((a, b) => (this.folder === DELETED ? b.deleted - a.deleted : b.pinned - a.pinned || b.updated - a.updated));
  }

  createRow(note) {
    const [name, info, pin] = [el('b'), el('span'), icon('pin')];
    const row = el('div', { className: 'note', tabIndex: 0 }, el('div', {}, name, pin), info);
    row.dataset.note = note.id;
    row.setAttribute('role', 'option');
    row.onclick = () => this.open(note);
    row.oncontextmenu = (event) => { event.preventDefault(); this.showMenu(note, event.clientX, event.clientY); };
    row.onkeydown = ({ key }) => {
      const next = { ArrowDown: row.nextElementSibling, ArrowUp: row.previousElementSibling }[key];
      if (key === 'Enter') this.open(note);
      else if (key === 'Delete' && !note.deleted) this.remove(note);
      else if (next?.dataset.note) { this.open(notes.get(next.dataset.note), false); next.focus(); }
    };
    row.update = () => {
      name.textContent = titleOf(note);
      pin.toggleAttribute('hidden', !note.pinned || Boolean(note.deleted));
      info.textContent = [noteTime(note.deleted || note.updated), !this.folder && note.folder, linesOf(note)[1]].filter(Boolean).join(' · ');
      row.setAttribute('aria-selected', note === this.note);
    };
    return row;
  }

  render() {
    this.frame ||= requestAnimationFrame(() => {
      this.frame = 0;
      if (this.folder && this.folder !== DELETED && !foldersOf().includes(this.folder)) this.folder = '';
      if (this.note && !notes.has(this.note.id)) this.note = null; // 别的设备彻底删掉了
      const list = this.shown();
      for (const id of this.rows.keys()) if (!notes.has(id)) this.rows.delete(id);
      const nodes = list.map((note) => {
        if (!this.rows.has(note.id)) this.rows.set(note.id, this.createRow(note));
        const row = this.rows.get(note.id);
        row.update();
        return row;
      });
      if (!nodes.length) nodes.push(el('p', { className: 'hint', textContent: this.query.value.trim() ? t`没找到` : this.folder === DELETED ? t`这里是空的。删掉的会在这里留 30 天。` : t`还没有白板` }));
      if (nodes.length !== this.list.children.length || nodes.some((node, i) => node !== this.list.children[i])) this.list.replaceChildren(...nodes);
      this.where.replaceChildren(el('b', { textContent: this.folder === DELETED ? t`最近删除` : this.folder || t`全部白板` }), icon('down'));
      this.showNote();
    });
  }

  // ---------- 右边 ----------

  showNote() {
    const { note, input } = this;
    this.page.classList.toggle('none', !note);
    if (!note) return;
    if (input.value !== note.text) { // 换了一条，或者别的设备改了它
      const at = input.selectionStart;
      input.value = note.text;
      input.setSelectionRange(at, at);
    }
    input.readOnly = Boolean(note.deleted);
    this.tools.hidden = Boolean(note.deleted);
    this.old.hidden = !note.deleted;
    this.pin.title = note.pinned ? t`取消置顶` : t`置顶`;
    this.pin.setAttribute('aria-pressed', note.pinned);
    this.about.textContent = note.failed ? t`还没存上：${note.failed}` : noteTime(note.updated);
    this.about.title = this.about.textContent;
    this.about.classList.toggle('failed', Boolean(note.failed));
    this.showFill();
  }

  // 没选中文字，就是光标所在的那一行
  picked() {
    const { value, selectionStart: from, selectionEnd: to } = this.input;
    if (from !== to) return value.slice(from, to).replace(/\n+$/, ''); // 末尾的换行会让它直接跑起来
    return value.slice(value.slice(0, from).lastIndexOf('\n') + 1).split('\n')[0].trim();
  }

  showFill() {
    const view = termInUse();
    const { selectionStart: from, selectionEnd: to } = this.input;
    this.fillButton.disabled = !view;
    this.fillButton.textContent = !view ? t`先开一个终端` : from === to ? t`把这一行填进「${view.label}」` : t`把选中的填进「${view.label}」`;
    this.fillButton.title = t`只是填进去，回车才运行。${isMac ? '⌘' : 'Ctrl'} + 回车也行`;
  }

  fill() {
    const view = termInUse();
    if (!view) return;
    const text = this.picked();
    if (!text.trim()) return toast(t`这一行是空的`);
    saveNote(this.note);
    view.panel.setActive();
    fillTerminal(view, text);
  }

  showPage(on) { this.element.classList.toggle('reading', on); } // 窄的时候，列表和正文只看得见一个

  follow(note) { // 眼前写的字不动，只是换了它属于哪一条
    this.note = note;
    this.panel.updateParameters({ note: note.id });
  }

  open(note, reading = true) {
    if (this.note && this.note !== note) {
      saveNote(this.note);
      if (isBlank(this.note)) notes.delete(this.note.id);
    }
    if (this.note !== note) {
      this.follow(note);
      this.input.value = note.text;
      const at = reading ? note.text.length : 0;
      this.input.setSelectionRange(at, at);
      this.input.scrollTop = 0;
    }
    if (reading) {
      this.showPage(true);
      this.input.focus({ preventScroll: true });
    }
    this.render();
  }

  create(folder = this.folder === DELETED ? '' : this.folder) {
    this.query.value = '';
    this.folder = folder;
    const blank = this.note && notes.has(this.note.id) && isBlank(this.note) && !this.note.deleted;
    if (blank) this.note.folder = folder;
    this.open(blank ? this.note : addNote('', folder));
  }

  // ---------- 整理 ----------

  next(note) { // 这条要从列表里走了，接着看哪条
    const list = this.shown();
    const at = list.indexOf(note);
    return () => {
      if (this.note !== note) return this.render();
      const after = list[at + 1] ?? list[at - 1];
      this.note = null;
      if (after) this.open(after, false);
      else { this.showPage(false); this.render(); }
    };
  }

  remove(note) {
    const goOn = this.next(note);
    if (isBlank(note)) {
      notes.delete(note.id);
      return goOn();
    }
    changeNote(note, { deleted: now() });
    goOn();
    toast(t`删掉了，30 天内能在「最近删除」里找到`, { button: t`撤销`, ms: 5000, onClick: () => { changeNote(note, { deleted: null }); this.open(note); } });
  }

  restore(note) {
    const goOn = this.next(note);
    changeNote(note, { deleted: null });
    goOn();
    toast(t`恢复了`);
  }

  async purge(list) {
    const title = list.length > 1 ? t`彻底删除这 ${list.length} 条？` : t`彻底删除「${titleOf(list[0])}」？`;
    if (await ask(title, t`删掉以后找不回来。`, [['end', t`彻底删除`, 'danger'], ['cancel', t`取消`]]) !== 'end') return;
    const goOn = list.length === 1 && this.next(list[0]);
    writes++;
    try {
      for (const note of list) {
        await api('DELETE', `/api/notes/${note.id}`);
        clearTimeout(note.timer);
        notes.delete(note.id);
      }
    } catch (error) {
      toastError(error);
    }
    writes++;
    if (goOn && !notes.has(list[0].id)) goOn();
    this.render();
  }

  showMenu(note, x, y) {
    showMenu(x, y, note.deleted ? [
      ['restore', t`恢复`, () => this.restore(note)],
      ['purge', t`彻底删除`, () => this.purge([note]), 'danger'],
    ] : [
      ['pin', note.pinned ? t`取消置顶` : t`置顶`, () => changeNote(note, { pinned: !note.pinned })],
      ['move', t`移到文件夹…`, () => this.showMove(note, x, y)],
      ['copy', t`复制全部`, () => copyText(note.text)],
      ['delete', t`删除`, () => this.remove(note), 'danger'],
    ]);
  }

  showMove(note, x, y) {
    const move = (folder) => changeNote(note, { folder });
    showMenu(x, y, [
      ...foldersOf().filter((folder) => folder !== note.folder).map((folder) => ['folder', folder, () => move(folder)]),
      note.folder && ['out', t`从「${note.folder}」里拿出来`, () => move('')],
      ['new', t`新文件夹…`, async () => { const folder = await askText(t`文件夹叫什么？`); if (folder) move(folder); }],
    ]);
  }

  showFolders(x, y) {
    const all = [...notes.values()];
    const alive = all.filter(({ deleted }) => !deleted);
    const deleted = all.filter((note) => note.deleted);
    const { folder } = this;
    const go = (to) => () => {
      this.folder = to;
      this.query.value = '';
      const list = this.shown();
      if (list.length && !list.includes(this.note)) this.open(list[0], false);
      else if (!list.length && to === DELETED) this.note = null;
      this.render();
    };
    const rename = async () => {
      const name = await askText(t`文件夹叫什么？`, folder);
      if (!name || name === folder) return;
      all.filter((note) => note.folder === folder).forEach((note) => changeNote(note, { folder: name }));
      this.folder = name;
      this.render();
    };
    const real = folder && folder !== DELETED;
    showMenu(x, y, [
      ['all', t`全部白板`, go(''), 'count', String(alive.length)],
      ...foldersOf().map((name) => ['folder', name, go(name), 'count', String(alive.filter((note) => note.folder === name).length)]),
      ['deleted', t`最近删除`, go(DELETED), 'count', String(deleted.length)],
      ['new', t`新文件夹…`, async () => { const name = await askText(t`文件夹叫什么？`); if (name) this.create(name); }, 'first'],
      real && ['rename', t`给「${folder}」改名…`, rename],
      real && ['dissolve', t`去掉「${folder}」，里面的留着`, () => all.filter((note) => note.folder === folder).forEach((note) => changeNote(note, { folder: '' }))],
      folder === DELETED && deleted.length > 0 && ['empty', t`全部彻底删除…`, () => this.purge(deleted), 'danger'],
    ]);
  }

  find() {
    this.showPage(false);
    this.query.focus();
    this.query.select();
  }
  focus() { requestAnimationFrame(() => { if (this.panel.isActive && !typingElsewhere()) this.input.focus({ preventScroll: true }); }); }
  nudge() { this.load(); }
  restyle() {}
  dispose() {
    clearInterval(this.timer);
    document.removeEventListener('selectionchange', this.onSelect);
    document.removeEventListener('visibilitychange', this.onBack);
    if (this.note) saveNote(this.note);
    if (notesView === this) notesView = null;
  }
}

function openNotes(fresh) {
  if (!panelOf(NOTES)) {
    const beside = dock.activeGroup && !narrow.matches && dock.width > 800; // 地方够就放在终端右边，两个都看得见
    dock.addPanel({ id: 'notes', component: 'notes', title: t`白板`, ...(beside && { position: { referenceGroup: dock.activeGroup, direction: 'right' }, initialWidth: Math.min(620, dock.activeGroup.width / 2) }) });
  }
  const panel = panelOf(NOTES);
  panel.api.setActive();
  if (fresh) panel.view.content.create();
  else panel.view.content.showPage(true); // 接着写上次那条
  focusActive();
}

// 再按一次就回到终端
function toggleNotes() {
  if (activeView()?.name !== NOTES) return openNotes();
  termInUse()?.panel.setActive();
  focusActive();
}
