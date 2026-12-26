'use strict';

// ---------- 分屏 ----------

function createTab() {
  const title = el('span');
  const close = el('button', {}, icon('close'));
  close.onpointerdown = (event) => event.preventDefault(); // 不然会被当成开始拖标签
  return {
    element: el('div', { className: 'tab' }, title, close),
    init({ title: text, api: panelApi }) {
      title.textContent = text;
      const { component } = panelApi;
      const page = component === 'monitor' || component === 'notes';
      if (!page) title.title = t`双击改名`;
      close.title = page ? t`关闭` : component === 'term' ? t`关闭标签（这是你自己 tmux 里的，会继续跑）` : t`关闭并结束这个终端`;
      close.onclick = (event) => { event.stopPropagation(); closeTab(panelApi.id); };
      title.ondblclick = () => renameInline(title, dock.getPanel(panelApi.id).view.content.name);
      panelApi.onDidTitleChange(({ title: next }) => { if (!title.renaming) title.textContent = next; });
    },
  };
}

function createGroupActions(group) {
  const split = (name, direction, title) =>
    el('button', { title, onclick: () => createSession({ referenceGroup: group, direction }) }, icon(name));
  const pane = (act, title) => el('button', { title, onpointerenter: ({ target }) => { target.title = [title, chordLabel(keyFor(act))].filter(Boolean).join('  '); }, onclick: () => { group.activePanel?.api.setActive(); ACTIONS[act](); } }, icon(act));
  const tmux = el('span', { className: 'tmux-actions', hidden: true }, 'tmux',
    pane('addPane', t`在右边加一格`), pane('closePane', t`关掉正用着的这一格`), pane('evenPanes', t`全部等分`));
  const show = () => { tmux.hidden = group.activePanel?.view.contentComponent !== 'term'; };
  let watching;
  return {
    element: el('div', { className: 'group-actions' }, tmux,
      el('button', { title: t`常用命令`, className: 'star', onclick: ({ currentTarget }) => { group.activePanel?.api.setActive(); const { left, bottom } = currentTarget.getBoundingClientRect(); openSnippets(left, bottom + 4); } }, icon('star')),
      el('button', { title: t`搜索输出`, onclick: () => finder.open(group.activePanel?.view.content) }, icon('find')),
      split('right', 'right', t`在右边新建一个终端`), split('below', 'below', t`在下面新建一个终端`)),
    init() { seatPets(group); watching = group.api.onDidActivePanelChange(show); show(); },
    dispose() { watching?.dispose(); },
  };
}

const VIEWS = { cards: CardView, term: TermView, monitor: MonitorView, notes: NotesView };
const isPage = (address) => address === MONITOR || address === NOTES; // 不是终端
const dockTheme = () => window['dockview-core'][theme().dock];
let dock = createDock();
window.webterm.dock = () => dock;

function createDock() {
  const { createDockview } = window['dockview-core'];
  const created = createDockview($('#dock'), {
    theme: dockTheme(),
    defaultRenderer: 'always', // 切标签时不把终端从页面上摘下来
    defaultTabComponent: 'tab',
    createComponent: ({ name }) => {
      if (!Object.hasOwn(VIEWS, name)) throw new Error(t`不认识的面板类型 ${name}`);
      return new VIEWS[name]();
    },
    createTabComponent: createTab,
    createRightHeaderActionComponent: createGroupActions,
    createWatermarkComponent: () => ({
      element: el('div', { className: 'empty', textContent: t`点左边的「新建终端」开一个。\n关掉浏览器它也一直在，点 × 才会结束。` }),
      init() {},
    }),
  });
  created.onDidLayoutChange(findTop);
  created.onDidAddPanel(renderSide);
  created.onDidRemovePanel(renderSide);
  created.onDidActivePanelChange(() => { if (activeView()?.term) lastTerm = activeView(); showOne(); readNews(); renderSide(); });
  // 从侧栏拖进来的终端，放哪边就停哪边
  created.onUnhandledDragOver((event) => { if (dragged) event.accept(); });
  created.onDidDrop(({ position, group }) => { if (dragged) placeSession(dragged, position, group); });
  return created;
}

// 布局恢复到一半失败的 dockview 内部状态是坏的，clear() 救不回来，只能换一个新的
function replaceDock() {
  try { dock.dispose(); } catch (error) { console.error(error); }
  $('#dock').replaceChildren();
  dock = createDock();
}

const views = () => dock.panels.map((panel) => panel.view.content);
const focusActive = () => dock.activePanel?.view.content.focus();

const isOwn = (address) => !address.startsWith('tmux:');
const bareName = (address) => isOwn(address) ? address : address.slice(5);
const panelOf = (address) => dock.panels.find(({ view }) => view.content.name === address);

function openSession(address, position, { cwd, title } = {}) {
  const existing = panelOf(address);
  if (existing) existing.api.setActive();
  else {
    const [component, session] = [isOwn(address) ? 'cards' : 'term', bareName(address)];
    const known = sessions.find((s) => s.name === address);
    let id = `${component}:${session}`;
    while (dock.getPanel(id)) id += '+'; // id 建好就不变，原来叫这个的那个可能已经改了名
    dock.addPanel({ id, component, title: session, params: { session, cwd, title, key: known && keyOf(known) }, position });
  }
  focusActive();
}

const DIRECTION = { left: 'left', right: 'right', top: 'above', bottom: 'below', center: 'within' };

function placeSession(address, position, group) {
  const panel = panelOf(address);
  const direction = DIRECTION[position];
  if (!panel) return openSession(address, group ? { referenceGroup: group, direction } : { direction }, sessions.find((s) => s.name === address));
  if (panel.group === group && (position === 'center' || group.panels.length === 1)) return panel.api.setActive();
  if (group) panel.api.moveTo({ group, position });
  else panel.api.moveTo({ group: dock.addGroup({ direction }) });
  panel.api.setActive();
}

async function createSession(position) {
  const near = position?.referenceGroup?.activePanel ?? dock.activePanel;
  const cwd = { here: near?.view.content.cwd ?? termInUse()?.cwd, custom: prefs.startPath }[prefs.start];
  try {
    openSession((await api('POST', '/api/sessions', { cwd })).name, position, { cwd: prefs.start === 'here' ? cwd : undefined });
  } catch (error) {
    toastError(error);
  }
  refreshSessions();
}

// ---------- 排列 ----------

const ARRANGE = {
  columns: { label: t`左右并排`, columns: (n) => n },
  rows: { label: t`上下并排`, columns: () => 1 },
  grid: { label: t`铺成网格`, columns: (n) => Math.ceil(Math.sqrt(n)) },
  tabs: { label: t`合成一组标签`, columns: null },
};

// 把所有开着的终端重新排好。先合成一组再切开，结果只看终端的先后，和原来怎么摆无关
function arrange({ columns }) {
  const { panels, activePanel } = dock;
  if (panels.length < 2) return toast(t`先多开几个终端，再来排列`);
  for (const panel of panels.slice(1)) panel.api.moveTo({ group: panels[0].group });
  if (columns) {
    const across = columns(panels.length);
    panels.forEach((panel, i) => {
      if (!i) return;
      if (i < across) panel.api.moveTo({ group: panels[i - 1].group, position: 'right' });
      else panel.api.moveTo({ group: panels[i - across].group, position: 'bottom' });
    });
    const { width, height } = dock;
    panels.slice(0, across).forEach(({ group }) => group.api.setSize({ width: width / across }));
    panels.forEach(({ group }, i) => group.api.setSize({ height: height / Math.ceil((panels.length - i % across) / across) }));
  }
  activePanel.api.setActive();
  focusActive();
}

function renderArrange() {
  $('#arrange').replaceChildren(
    el('div', { className: 'modes' }, ...Object.entries(ARRANGE).map(([key, mode]) => {
      const button = el('button', { onclick: () => { $('#arrange').hidden = true; arrange(mode); } }, icon(key), mode.label);
      button.dataset.arrange = key;
      return button;
    })),
    el('p', { textContent: t`也可以直接拖：把标签，或者左边列表里的终端，拖到另一个终端的左、右、上、下边缘再松手，就停在那一边；拖到中间就合成一组。中间的分隔线能拖着调大小。` }));
}

// ---------- 关闭 ----------

const SHELLS = new Set(['bash', 'sh', 'zsh', 'fish']);
const doomed = new Map(); // 已经关掉、过几秒才真的结束的终端 → 定时器。这几秒里可以反悔

// 自己的终端，关闭就是结束；里面还有程序在跑才问一句
async function closeTab(id) {
  const panel = dock.getPanel(id);
  if (!panel) return;
  const { name: address, state } = panel.view.content;
  if (isPage(address) || !isOwn(address) || state === 'missing') return panel.api.close();
  await refreshSessions();
  const session = sessions.find((s) => s.name === address);
  if (session && !SHELLS.has(session.command)) {
    const answer = await ask(t`「${session.command}」还在跑`, t`关掉这个终端，它就会停下来。`,
      [['end', t`结束它`, 'danger'], ['keep', t`留在后台继续跑`], ['cancel', t`取消`]]);
    if (answer === 'cancel') return focusActive();
    dock.getPanel(id)?.api.close();
    if (answer === 'end') await endSession(address);
    else toast(t`它在后台继续跑，点左边列表里的名字就能再打开`, { ms: 5000 });
    await refreshSessions();
    return;
  }
  panel.api.close();
  if (!session) return;
  const seconds = Number(prefs.undo);
  if (!seconds) return endSession(address);
  const undo = () => { clearTimeout(doomed.get(address)); doomed.delete(address); openSession(address, undefined, session); };
  doomed.set(address, setTimeout(() => endSession(address), seconds * 1000));
  renderSide();
  toast(t`终端已关闭`, { button: t`撤销`, onClick: undo, ms: seconds * 1000 - 200 });
}

async function endSession(address) {
  clearTimeout(doomed.get(address));
  doomed.delete(address);
  try {
    await api('DELETE', `/api/sessions/${encodeURIComponent(address)}`);
  } catch (error) {
    toastError(error);
  }
  await refreshSessions();
}

// 还没到点就关了页面：别忘了结束
window.addEventListener('pagehide', () => {
  for (const address of doomed.keys()) fetch(`/api/sessions/${encodeURIComponent(address)}`, { method: 'DELETE', keepalive: true });
});

function ask(title, text, choices) {
  return new Promise((resolve) => {
    const dialog = el('dialog', { className: 'ask' }, el('h2', { textContent: title }), el('p', { textContent: text }),
      el('div', {}, ...choices.map(([value, label, className = '']) => el('button', { textContent: label, className, value, autofocus: value === 'cancel', onclick: () => dialog.close(value) }))));
    dialog.onclose = () => { dialog.remove(); resolve(dialog.returnValue || 'cancel'); };
    document.body.append(dialog);
    dialog.showModal();
  });
}

// ---------- 布局 ----------

let saveTimer; // 有值表示改了还没存
function saveLayoutSoon() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(saveLayout, 400);
}
async function saveLayout() {
  if (!saveTimer) return;
  clearTimeout(saveTimer);
  saveTimer = null;
  // 别的设备上开着没人看的旧页面不该盖掉这边的布局
  if (!document.hasFocus()) return;
  const layout = dock.toJSON();
  delete layout.grid.maximizedNode; // 手机上的放大只管手机
  await api('PUT', '/api/layout', layout).catch(toastError);
}

async function loadLayout() {
  let layout;
  try {
    layout = await api('GET', '/api/layout');
  } catch (error) {
    return toastError(error); // 没读到不等于没有：这次不自动保存，免得把原来的盖掉
  }
  if (layout) {
    await refreshSessions();
    try {
      renameInLayout(layout);
      dock.fromJSON(layout);
    } catch (error) {
      console.error(error);
      replaceDock();
      toast(t`上次的布局读不出来，从空白开始`, { ms: 6000 });
    }
  }
  dock.onDidLayoutChange(saveLayoutSoon);
  showOne();
  focusActive();
  await refreshSessions();
  const { panels } = dock;
  if (!sessions.some((s) => s.own) && !panels.some((p) => p.api.component === 'cards')) createSession(); // 一个都没有，直接给一个能用的
}

// ---------- 侧栏 ----------

let sessions = [];
let dragged = null; // 正从侧栏往外拖的终端
const rows = new Map(); // 终端地址 → 那一行。留着反复用，刷新时不打断点击和拖动

function age(created) {
  const minutes = Math.floor((Date.now() / 1000 - created) / 60);
  if (minutes < 1) return t`刚开`;
  if (minutes < 60) return t`开了 ${minutes} 分钟`;
  if (minutes < 48 * 60) return t`开了 ${Math.floor(minutes / 60)} 小时`;
  return t`开了 ${Math.floor(minutes / 1440)} 天`;
}

function createRow(address) {
  const row = el('div', { className: 'row', draggable: true, tabIndex: 0 });
  const badge = el('span', { className: 'badge' });
  const name = el('span', { className: 'name' });
  const info = el('span', { className: 'info' });
  const rename = el('button', { title: t`改名`, onclick: (event) => { event.stopPropagation(); renameInline(name, address); } }, icon('pencil'));
  const more = el('button', { title: t`更多`, onclick: (event) => { event.stopPropagation(); showRowMenu(address, event.clientX, event.clientY); } }, icon('more'));
  rename.dataset.act = 'rename';
  more.dataset.act = 'more';
  row.dataset.session = address;
  row.append(badge, el('span', { className: 'words' }, name, info), rename, more);
  row.oncontextmenu = (event) => {
    if (name.renaming) return;
    event.preventDefault();
    showRowMenu(address, event.clientX, event.clientY);
  };
  const open = () => openSession(address, undefined, sessions.find((s) => s.name === address));
  row.onclick = () => { if (!name.renaming) { open(); setDrawer(false); } };
  row.onkeydown = (event) => { if (event.target === row && event.key === 'Enter') open(); };
  name.ondblclick = () => renameInline(name, address);
  row.ondragstart = (event) => {
    if (name.renaming) return event.preventDefault();
    dragged = address;
    event.dataTransfer.setData('text/plain', name.textContent);
    event.dataTransfer.effectAllowed = 'move';
  };
  row.ondragend = () => { dragged = null; markSpot(null); };
  row.update = (session) => {
    const { own, title, cwd, command, created, windows, gone } = session;
    const news = !gone && newsOf(session);
    const panel = panelOf(address);
    const view = panel?.view.content;
    const where = view?.cwd || cwd || '';
    const label = title || view?.title || (own ? ownLabel(address, where) : bareName(address));
    const busy = command && !SHELLS.has(command) ? command : view?.running;
    if (!name.renaming) name.textContent = label;
    badge.textContent = ([...label][0] ?? '') + (own && !title ? twinNumber(address, where) : '');
    const last = view?.cards?.at(-1)?.command ?? session.last;
    info.textContent = gone ? t`已经不在了` : news ? newsBrief(news) : [busy ? t`${busy} 在跑` : session.was?.length ? t`重启前在跑 ${session.was.join('、')}` : prefs.sideInfo === 'command' && last ? `❯ ${last}` : shortPath(where), !panel && t`后台`, windows > 1 && t`${windows} 个窗口`].filter(Boolean).join(' · ');
    row.title = [label, shortPath(where), created && age(created)].filter(Boolean).join('\n');
    row.classList.toggle('unread', Boolean(news));
    row.classList.toggle('busy', Boolean(busy));
    row.classList.toggle('away', !panel);
    row.classList.toggle('active', Boolean(panel) && panel === dock.activePanel);
  };
  return row;
}

// 先后由服务端定，自己的在前；布局里有、但已经不在了的也列出来
function sideOrder() {
  const alive = sessions.filter(({ name }) => !doomed.has(name));
  const known = new Set(sessions.map(({ name }) => name));
  const gone = dock.panels.map(({ view }) => view.content).filter(({ name, state }) => !known.has(name) && state === 'missing')
    .map(({ name, cwd, title }) => ({ name, cwd, title, own: isOwn(name), gone: true }));
  return [...alive.filter((s) => s.own), ...gone, ...alive.filter((s) => !s.own)];
}

// 在侧栏里拖一行，换它的位置。自己的终端和 tmux 会话各排各的
const sideList = $('#sessions');
let spot = null; // 松手会放在哪：{ row, after }

function markSpot(next) {
  spot?.row.classList.remove('spot-before', 'spot-after');
  spot = next;
  spot?.row.classList.add(spot.after ? 'spot-after' : 'spot-before');
}

function spotAt(y) {
  const peers = [...sideList.querySelectorAll('.row')].filter(({ dataset }) => isOwn(dataset.session) === isOwn(dragged));
  const below = peers.find((row) => { const { top, height } = row.getBoundingClientRect(); return y < top + height / 2; });
  return below ? { row: below, after: false } : { row: peers.at(-1), after: true };
}

sideList.ondragover = (event) => {
  if (!dragged) return;
  event.preventDefault();
  event.dataTransfer.dropEffect = 'move';
  markSpot(spotAt(event.clientY));
};
sideList.ondragleave = ({ relatedTarget }) => { if (!sideList.contains(relatedTarget)) markSpot(null); };
sideList.ondrop = (event) => {
  if (!dragged) return;
  event.preventDefault();
  const { row, after } = spotAt(event.clientY);
  markSpot(null);
  if (row.dataset.session !== dragged) moveSession(dragged, row.dataset.session, after);
};

async function moveSession(address, target, after) {
  const moved = sessions.find(({ name }) => name === address);
  if (!moved) return;
  const put = (list) => {
    const rest = list.filter(({ name }) => name !== address);
    const at = rest.findIndex(({ name }) => name === target);
    rest.splice(at < 0 ? rest.length : at + after, 0, moved);
    return rest;
  };
  sessions = put(sessions); // 先动，不等服务端
  renderSide();
  try {
    await refreshing; // 正在路上的那次还是旧的先后
    sessions = put(sessions);
    await api('PUT', '/api/order', { names: sessions.map(({ name }) => name) });
  } catch (error) {
    toastError(error);
  }
  refreshSessions();
}

let sideFrame = 0;
function renderSide() {
  sideFrame ||= requestAnimationFrame(() => {
    sideFrame = 0;
    const order = sideOrder();
    for (const address of rows.keys()) if (!order.some(({ name }) => name === address)) rows.delete(address);
    const nodes = [];
    order.forEach((session, i) => {
      if (!session.own && (i === 0 || order[i - 1].own)) nodes.push(sideHeading);
      if (!rows.has(session.name)) rows.set(session.name, createRow(session.name));
      const row = rows.get(session.name);
      row.update(session);
      nodes.push(row);
    });
    if (nodes.length !== sideList.children.length || nodes.some((node, i) => node !== sideList.children[i])) sideList.replaceChildren(...nodes);
    const active = dock.activePanel?.view.content;
    $('#new').title = `${t`新建终端`} ${chordLabel(keyFor('new'))}`;
    $('#new kbd').textContent = chordLabel(keyFor('new'));
    $('#notes-btn').title = `${t`白板：先写好，再填进终端`} ${chordLabel(keyFor('notes'))}`;
    $('#new-note').title = `${t`新建白板`} ${chordLabel(keyFor('newNote'))}`;
    $('#board').classList.toggle('active', active?.name === NOTES);
    $('#settings-btn').title = `${t`设置`} ${chordLabel(keyFor('settings'))}`;
    $('#files-btn').title = `${t`看文件夹里有什么`} ${chordLabel(keyFor('files'))}`;
    $('#side-btn').title = `${prefs.rail ? t`展开侧栏` : t`收起侧栏`} ${chordLabel(keyFor('side'))}`;
    for (const view of views()) if (view.panel && view.panel.title !== view.tabTitle) view.panel.setTitle(view.tabTitle); // 编号跟着别的终端变
    const unread = sessions.filter(newsOf).length;
    document.title = [unread && `(${unread})`, active ? `${active.label} — WebTerm` : 'WebTerm'].filter(Boolean).join(' ');
    renderBar(unread);
    followFiles();
  });
}
const sideHeading = el('h3', { textContent: t`你自己的 tmux 会话` });

let refreshing;
function refreshSessions({ quiet = false } = {}) {
  refreshing ??= api('GET', '/api/sessions').then((list) => {
    sessions = list;
    adoptNames();
    for (const { name, title } of sessions) panelsByName.get(name)?.setTitle(title);
    checkNews();
  }, (error) => { if (!quiet) toastError(error); }).finally(() => { refreshing = null; renderSide(); });
  return refreshing;
}
setInterval(() => { if (!document.hidden || prefs.notify) refreshSessions({ quiet: true }); }, 4000); // 别的设备开的、改的，还有后台在跑什么

// tmux 给会话的编号。tmux 重启后编号会从头来，所以带上创建时间
const keyOf = ({ own, id, created }) => `${own ? 'own' : 'tmux'} ${id} ${created}`;

// 开着的终端按编号认会话：谁改了名，就跟着换称呼
function adoptNames() {
  const moves = [];
  for (const view of panelsByName.values()) {
    const same = view.key && sessions.find((s) => keyOf(s) === view.key);
    if (same && same.name !== view.name) moves.push([view, same.name]);
  }
  for (const map of [terms, panelsByName, places]) {
    const moved = moves.map(([view, name]) => [name, map.get(view.name)]);
    moves.forEach(([view]) => map.delete(view.name)); // 先都拿走再放，两个互换名字也不会乱
    moved.forEach(([name, value]) => { if (value) map.set(name, value); });
  }
  for (const [view, name] of moves) {
    view.setSession(bareName(name));
    if (view.state === 'missing') view.fire('dial'); // 刚才拿旧名字去连，没找到
  }
  for (const session of sessions) {
    const view = panelsByName.get(session.name);
    if (!view || view.key === keyOf(session)) continue;
    view.key = keyOf(session);
    view.panel.updateParameters({ key: view.key });
  }
}

// 页面没开着的时候改的名：恢复布局之前先对一遍
function renameInLayout(layout) {
  for (const { params } of Object.values(layout.panels ?? {})) {
    const same = params?.key && sessions.find((s) => keyOf(s) === params.key);
    if (same) params.session = bareName(same.name);
  }
}

// ---------- 每一行的菜单 ----------

function showRowMenu(address, x, y) {
  const session = sessions.find((s) => s.name === address);
  const panel = panelOf(address);
  const own = isOwn(address);
  const name = rows.get(address)?.querySelector('.name');
  showMenu(x, y, [
    ['open', panel ? t`切到它` : own ? t`打开` : t`接上（attach）`, () => openSession(address, undefined, session)],
    session && panel && ['detach', own ? t`关掉标签，留在后台` : t`断开（detach），它继续跑`, () => panel.api.close()],
    session && ['rename', t`改名`, () => (document.body.classList.contains('rail') && panel ? renameInline(panel.view.tab.element.querySelector('span'), address) : renameInline(name, address))],
    session && !own && ['copy', t`复制 attach 命令`, () => copyText(session.attach)],
    ['kill', own ? t`结束` : t`删除这个 tmux 会话`, () => closeSession(address), 'danger'],
  ]);
}

// 每一项：[代号, 文字, 点了做什么, 样子, 小字]
function showMenu(x, y, items) {
  const menu = $('#row-menu');
  menu.replaceChildren(...items.filter(Boolean).map(([act, label, run, className = '', note = '']) => {
    const button = el('button', { textContent: label, className, title: note, onclick: () => { closeRowMenu(); run(); } });
    if (note) button.append(el('small', { textContent: note }));
    button.dataset.menu = act;
    return button;
  }));
  menu.hidden = false;
  menu.style.left = `${Math.min(x, innerWidth - menu.offsetWidth - 8)}px`;
  menu.style.top = `${Math.min(y, innerHeight - menu.offsetHeight - 8)}px`;
  menu.firstChild.focus();
}

function closeRowMenu() { $('#row-menu').hidden = true; }

$('#row-menu').onkeydown = (event) => {
  const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
  if (!step && event.key !== 'Escape') return;
  event.preventDefault();
  if (!step) { closeRowMenu(); return focusActive(); }
  const items = [...event.currentTarget.children];
  items[(items.indexOf(document.activeElement) + step + items.length) % items.length].focus();
};

// 结束一个会话。自己的、开着的，和标签上的 × 一样，能撤销；别的先问一句
async function closeSession(address) {
  const panel = panelOf(address);
  if (panel && (isOwn(address) || panel.view.content.state === 'missing')) return closeTab(panel.id);
  const session = sessions.find((s) => s.name === address);
  if (!session) return;
  const busy = !SHELLS.has(session.command);
  const inside = [busy && t`「${session.command}」还在跑，会一起停掉。`, session.windows > 1 && t`里面有 ${session.windows} 个窗口。`].filter(Boolean).join('');
  const answer = await (session.own
    ? ask(busy ? t`结束「${session.command}」？` : t`结束这个终端？`, t`它现在在后台，结束以后找不回来。`, [['end', t`结束它`, 'danger'], ['cancel', t`取消`]])
    : ask(t`删除 tmux 会话「${bareName(address)}」？`, t`${inside}删掉以后找不回来。`, [['end', t`删除`, 'danger'], ['cancel', t`取消`]]));
  if (answer === 'end') await endSession(address);
}

// 在原地变成输入框。回车或点别处保存，Esc 放弃。名字就是 tmux 会话的名字；自己的终端清空就回到自动的名字
function renameInline(node, address) {
  if (node.renaming || isPage(address)) return;
  const view = panelsByName.get(address);
  const bare = bareName(address);
  const before = view?.title || sessions.find((s) => s.name === address)?.title || (isOwn(address) && isAuto(bare) ? '' : bare);
  const input = el('input', { type: 'text', className: 'rename', value: before, placeholder: view?.label ?? node.textContent, maxLength: 60, spellcheck: false });
  node.renaming = true;
  node.replaceChildren(input);
  for (const type of ['pointerdown', 'mousedown', 'click', 'dblclick']) input.addEventListener(type, (event) => event.stopPropagation());
  let finished = false;
  const finish = async (save) => {
    if (finished) return;
    finished = true;
    node.renaming = false;
    const wanted = input.value.trim();
    node.textContent = (save && wanted) || view?.label || before || bare;
    if (save && wanted !== (isAuto(bare) && isOwn(address) ? '' : bare) && (wanted || isOwn(address))) {
      try {
        const { name } = await api('PATCH', `/api/sessions/${encodeURIComponent(address)}`, { name: wanted });
        if (wanted && bareName(name) !== wanted) toast(t`tmux 的名字里有些字不能用，改成了「${bareName(name)}」`, { ms: 5000 });
        await refreshing; // 正在路上的那次可能还是旧名字
        await refreshSessions(); // 开着的终端在这里换成新名字
      } catch (error) {
        toastError(error);
      }
    }
    view?.updateTitle();
    renderSide();
    focusActive();
  };
  input.onkeydown = (event) => {
    event.stopPropagation();
    if (event.isComposing || event.keyCode === 229) return;
    if (event.key === 'Enter') finish(true);
    if (event.key === 'Escape') finish(false);
  };
  input.onblur = () => finish(true);
  input.focus();
  input.select();
}

function renameActive() {
  const active = dock.activePanel;
  if (!active) return;
  const tab = active.view.tab.element.querySelector('span');
  renameInline(document.body.classList.contains('rail') ? tab : rows.get(active.view.content.name)?.querySelector('.name') ?? tab, active.view.content.name);
}

function setRail(rail) {
  prefs.rail = rail;
  savePrefs();
  document.body.classList.toggle('rail', rail && !narrow.matches);
  renderSide();
}
document.body.classList.toggle('rail', prefs.rail && !narrow.matches);

// 拖侧栏的边调宽窄
$('#side-edge').onpointerdown = (event) => {
  const edge = event.target;
  edge.setPointerCapture(event.pointerId);
  edge.onpointermove = ({ clientX }) => {
    prefs.side = Math.min(420, Math.max(180, clientX));
    document.documentElement.style.setProperty('--side', `${prefs.side}px`);
  };
  edge.onpointerup = () => { edge.onpointermove = edge.onpointerup = null; savePrefs(); focusActive(); };
};

// ---------- 接线 ----------

function step(offset) {
  const order = sideOrder().filter(({ name, own }) => own || panelOf(name));
  const at = order.findIndex(({ name }) => name === dock.activePanel?.view.content.name);
  if (order.length) openSession(order[(at + offset + order.length) % order.length].name, undefined, order[(at + offset + order.length) % order.length]);
}
const beside = (direction) => createSession(dock.activeGroup ? { referenceGroup: dock.activeGroup, direction } : undefined);
const resize = (offset) => { const size = prefs.size + offset; if (valid('size', size)) setPrefs({ size }); };

const ACTIONS = {
  new: () => createSession(),
  right: () => beside('right'),
  below: () => beside('below'),
  close: () => { if (dock.activePanel) closeTab(dock.activePanel.id); },
  rename: renameActive,
  go: (n) => { const target = sideOrder()[n - 1]; if (target) openSession(target.name, undefined, target); },
  next: () => step(1),
  previous: () => step(-1),
  columns: () => arrange(ARRANGE.columns),
  rows: () => arrange(ARRANGE.rows),
  grid: () => arrange(ARRANGE.grid),
  tabs: () => arrange(ARRANGE.tabs),
  side: () => setRail(!prefs.rail),
  find: () => finder.open(),
  snippets: () => {
    const { left, bottom } = (dock.activeGroup?.element.querySelector('.star') ?? $('#dock')).getBoundingClientRect();
    openSnippets(left, bottom + 4);
  },
  notes: () => toggleNotes(),
  newNote: () => openNotes(true),
  monitor: () => openMonitor(),
  files: () => { setFiles(!prefs.files); if (prefs.files) tree.querySelector('.here, [role=treeitem]')?.focus(); else focusActive(); },
  window: (n) => changeWindow('go', n),
  nextWindow: () => changeWindow('next'),
  previousWindow: () => changeWindow('previous'),
  addPane: () => changePanes('add'),
  closePane: () => changePanes('close'),
  evenPanes: () => changePanes('even'),
  raw: () => dock.activePanel?.view.content.toggleRaw?.(),
  clear: () => { const view = dock.activePanel?.view.content; if (view?.mode === 'idle') view.run('clear'); },
  bigger: () => resize(1),
  smaller: () => resize(-1),
  settings: () => openSettings(),
};

$('#new span').textContent = t`新建终端`;
$('#notes-btn span').textContent = t`白板`;
$('#notes-btn').prepend(icon('note'));
$('#new-note').append(icon('plus'));
$('#notes-btn').onclick = () => { setDrawer(false); openNotes(); };
$('#new-note').onclick = () => { setDrawer(false); openNotes(true); };
$('#arrange-btn span').textContent = t`排列`;
$('#files-btn span').textContent = t`文件`;
$('#settings-btn span').textContent = t`设置`;
$('#arrange-btn').title = t`左右并排、上下并排、网格`;
$('#new').prepend(icon('plus'));
$('#arrange-btn').prepend(icon('panels'));
$('#settings-btn').prepend(icon('gear'));
$('#side-btn').append(icon('side'));
$('#help-btn').append(icon('help'));
$('#help-btn').title = t`帮助：这是什么，怎么用`;
$('#help-btn').onclick = () => { setDrawer(false); openSettings('help'); };
$('#new').onclick = () => { setDrawer(false); createSession(); };
$('#side-btn').onclick = () => { if (narrow.matches) setDrawer(false); else setRail(!prefs.rail); focusActive(); };
$('#settings-btn').onclick = () => { setDrawer(false); openSettings(); };
$('#arrange-btn').onclick = () => {
  $('#arrange').hidden = !$('#arrange').hidden;
  renderArrange();
};
document.addEventListener('pointerdown', ({ target }) => {
  if (!target.closest('#arrange, #arrange-btn')) $('#arrange').hidden = true;
  if (!target.closest('#row-menu')) closeRowMenu();
}, true);
// 点标签栏、分隔条之后，键盘还是该打进当前终端
$('#dock').addEventListener('click', ({ target }) => { if (!target.closest('.term, .monitor, .notes, input')) focusActive(); });

const nudgeAll = () => views().forEach((view) => view.nudge());
window.addEventListener('online', nudgeAll);
document.addEventListener('visibilitychange', () => { if (!document.hidden) nudgeAll(); });

// 中文字形是用到才下载的，到货以后让 xterm 把之前用备用字体画的重画一遍
document.fonts.addEventListener('loadingdone', () => terms.forEach((term) => { term.clearTextureAtlas(); term.refresh(0, term.rows - 1); }));

setFiles(prefs.files && !narrow.matches);
loadFont().then(loadLayout);
