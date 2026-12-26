'use strict';

const $ = (selector) => document.querySelector(selector);
const terms = new Map(); // 终端地址 → xterm Terminal
const panelsByName = new Map(); // 终端地址 → TermView / CardView
window.webterm = { terms, views: panelsByName };

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

const ICONS = {
  help: 'M8 2a6 6 0 1 0 0 12A6 6 0 0 0 8 2zM6.3 6.5a1.7 1.7 0 1 1 2.6 1.4c-.6.4-.9.7-.9 1.4M8 11.3h.01',
  star: 'M8 2l1.8 3.9 4.2.5-3.1 2.9.8 4.2L8 11.4l-3.7 2.1.8-4.2L2 6.4l4.2-.5z',
  trash: 'M3 4.5h10M6.2 4.5v-2h3.6v2M4.3 4.5l.6 9h6.2l.6-9M6.8 7v4M9.2 7v4',
  copy: 'M6 5.5h7.5v8H6zM10 5.5v-3H2.5v8H6',
  note: 'M12.8 8.5v4.7H2.8V3.2h4.7M6.3 9.7l.5-2.2 5.3-5.3 1.7 1.7-5.3 5.3z',
  pin: 'M5.6 2.5h4.8l-.6 4 2 2.2H4.2l2-2.2zM8 8.7v4.8',
  back: 'M10 3.5L5.5 8l4.5 4.5',
  up: 'M8 13V3M4 7l4-4 4 4',
  pulse: 'M1.5 8.5h3l2-5.5 3 10 2-4.5h3',
  plus: 'M8 3v10M3 8h10',
  panels: 'M2.5 3h11v10h-11zM8 3v10M8 8h5.5',
  gear: 'M8 5.6a2.4 2.4 0 1 0 0 4.8 2.4 2.4 0 0 0 0-4.8zM8 1.8v1.8M8 12.4v1.8M1.8 8h1.8M12.4 8h1.8M3.6 3.6l1.3 1.3M11.1 11.1l1.3 1.3M3.6 12.4l1.3-1.3M11.1 4.9l1.3-1.3',
  side: 'M2.5 3h11v10h-11zM6 3v10',
  pencil: 'M3 13l.6-2.6 7-7 2 2-7 7zM9.3 4.7l2 2',
  close: 'M4 4l8 8M12 4l-8 8',
  right: 'M2.5 3h11v10h-11zM9.5 3v10M4.2 8h3.2M5.8 6.4v3.2',
  below: 'M2.5 3h11v10h-11zM2.5 9.5h11M6.4 6.2h3.2M8 4.6v3.2',
  columns: 'M2.5 3h11v10h-11zM6.2 3v10M9.8 3v10',
  addPane: 'M7.5 3h-5v10h5M7.5 3v10M12 5.3v5.4M9.3 8h5.4',
  closePane: 'M7.5 3h-5v10h5M7.5 3v10M10 6l4 4M14 6l-4 4',
  evenPanes: 'M2 3v10M8 3v10M14 3v10M4 8h2M10 8h2',
  rows: 'M2.5 3h11v10h-11zM2.5 6.3h11M2.5 9.7h11',
  grid: 'M2.5 3h11v10h-11zM8 3v10M2.5 8h11',
  folder: 'M2 4.5h4l1.5 1.7H14v6.3H2z',
  newFolder: 'M2 4.5h4l1.5 1.7H14v6.3H2zM8 7.6v3.4M6.3 9.3h3.4',
  file: 'M4 2.5h5l3 3v8H4zM9 2.5v3h3',
  next: 'M6.5 4.5L10 8l-3.5 3.5',
  down: 'M4.5 6.5L8 10l3.5-3.5',
  none: '',
  up: 'M4.5 9.5L8 6l3.5 3.5',
  find: 'M7 2.5a4.5 4.5 0 1 0 0 9 4.5 4.5 0 0 0 0-9zM10.4 10.4l3.1 3.1',
  menu: 'M2.5 4.5h11M2.5 8h11M2.5 11.5h11',
  upload: 'M8 10V2.5M5 5.5l3-3 3 3M2.5 10v3.5h11V10',
  eyeOff: 'M1.8 8S4 4 8 4s6.2 4 6.2 4-2.2 4-6.2 4-6.2-4-6.2-4zM3 13L13 3',
  more: 'M3.5 8h.01M8 8h.01M12.5 8h.01',
  target: 'M8 4.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7zM8 1.5v3M8 11.5v3M1.5 8h3M11.5 8h3',
  unfold: 'M4.5 3.5L8 7l3.5-3.5M4.5 8.5L8 12l3.5-3.5',
  fold: 'M4.5 7L8 3.5 11.5 7M4.5 12L8 8.5l3.5 3.5',
  eye: 'M1.8 8S4 4 8 4s6.2 4 6.2 4-2.2 4-6.2 4-6.2-4-6.2-4zM8 6.3a1.7 1.7 0 1 0 0 3.4 1.7 1.7 0 0 0 0-3.4z',
  tabs: 'M2.5 5.5h11V13h-11zM2.5 5.5V3h4v2.5M6.5 3h4v2.5',
};
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 16 16');
  svg.classList.add('icon');
  const path = document.createElementNS(svg.namespaceURI, 'path');
  path.setAttribute('d', ICONS[name]);
  svg.append(path);
  return svg;
}

// ---------- 提示条 ----------

let toastTimer;
function toast(message, { button, onClick, ms = 2500 } = {}) {
  const box = $('#toast');
  const hide = () => { box.hidden = true; };
  box.replaceChildren(el('span', { textContent: message }));
  if (button) box.append(el('button', { textContent: button, onclick: () => { hide(); onClick(); } }));
  box.hidden = false;
  if (box.matches(':popover-open')) box.hidePopover();
  box.showPopover(); // 设置窗口开着时也要在它上面
  clearTimeout(toastTimer);
  toastTimer = setTimeout(hide, ms);
}
const toastError = (error) => toast(error.message, { ms: 6000 });

// ---------- 接口 ----------

async function api(method, path, body) {
  let response;
  try {
    response = await fetch(path, { method, headers: { 'Accept-Language': LANG }, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new Error(t`连不上 WebTerm 服务`);
  }
  if (response.status === 401) location.reload(); // 登录过期，服务端会带去登录再回来
  if (!response.ok) throw Object.assign(new Error(await response.text()), { status: response.status });
  return response.status === 204 ? null : response.json();
}

// ---------- 复制 ----------

// http 页面没有 navigator.clipboard，只有这个老办法能用
function execCopy(text) {
  const before = document.activeElement;
  const picked = getSelection().rangeCount ? getSelection().getRangeAt(0) : null;
  const area = el('textarea', { value: text });
  area.style.cssText = 'position:fixed;top:0;left:0;opacity:0';
  document.body.append(area);
  area.select();
  let ok = false;
  try { ok = document.execCommand('copy'); } catch { /* 当作没复制成 */ }
  area.remove();
  before?.focus();
  if (picked && !picked.collapsed) { getSelection().removeAllRanges(); getSelection().addRange(picked); } // 选中的还选着
  return ok;
}

async function copyText(text) {
  let ok = false;
  if (navigator.clipboard) ok = await navigator.clipboard.writeText(text).then(() => true, () => false);
  if (ok || execCopy(text)) toast(t`已复制 ${[...text].length} 个字`);
  else toast(t`浏览器拦住了自动复制`, { button: t`点一下复制`, ms: 15000, onClick: () => { copyText(text); focusActive(); } });
}

// 设置里的「选中就复制」
document.addEventListener('pointerup', ({ target, button }) => {
  const view = panelsByName.get(target.closest?.('.term')?.dataset.session);
  if (!prefs.copySelect || button || !view || target.closest('button, textarea')) return;
  setTimeout(() => { // 等浏览器和 xterm 把选区定下来
    const text = view.deck?.contains(getSelection().anchorNode) ? getSelection().toString() : view.term.getSelection();
    if (text.trim()) copyText(text);
  });
});

// OSC 52：tmux 里选中文字后靠它把内容交给终端。格式是「目标;base64」，内容为 ? 表示想读剪贴板，不给读。
function onOsc52(data) {
  const payload = data.slice(data.indexOf(';') + 1);
  if (payload && payload !== '?') {
    try {
      copyText(new TextDecoder().decode(Uint8Array.from(atob(payload), (c) => c.charCodeAt(0))));
    } catch { /* 不是合法 base64 */ }
  }
  return true;
}

// ---------- 按键 ----------

// 返回这个按键要做的事；null 表示照常交给 xterm
function keyAction(event, term) {
  if (event.isComposing || event.keyCode === 229) return null;
  const key = event.key.toLowerCase();
  const { ctrlKey, shiftKey, altKey, metaKey } = event;
  if (key === 'enter' && shiftKey && !ctrlKey && !altKey && !metaKey) return 'newline';
  if (altKey) return null;
  if (isMac) return metaKey && !ctrlKey && key === 'c' && term.hasSelection() ? 'copy' : null;
  if (!ctrlKey || metaKey) return null;
  if (key === 'c' && (shiftKey || term.hasSelection())) return 'copy';
  if (key === 'v') return 'paste';
  return null;
}

// ---------- 终端 ----------

// 连接状态机：状态 → 事件 → 下一个状态。没列出来的事件在那个状态下不起作用。
const LOST = { ended: 'ended', detached: 'detached', missing: 'missing', drop: 'retrying' };
const NEXT = {
  connecting: { open: 'open', ...LOST },
  open: LOST,
  retrying: { dial: 'connecting' },
  detached: { dial: 'connecting' },
  missing: { dial: 'connecting' },
  ended: {},
};
const CLOSE_EVENT = { 4001: 'ended', 4002: 'detached', 4004: 'missing' };

const ACK_EVERY = 64 * 1024;
const INPUT_CHUNK = 64 * 1024; // 一帧太大的话，慢网络上传期间心跳会超时
const CONNECT_TIMEOUT = 10000;

// 正在改名或者开着对话框时，别把焦点抢回终端
const typingElsewhere = () => Boolean(document.querySelector('dialog[open], input.rename, .find input:focus, .notes input:focus'));

// 原样显示一个终端：画面全由 xterm 画。用户自己 tmux 里的会话用它；CardView 在它上面加卡片。
class TermView {
  // 用户自己那份 tmux 里的会话，在接口里带 tmux: 前缀
  static address(session) { return `tmux:${session}`; }

  constructor() {
    this.screen = el('div', { className: 'term-screen' });
    this.overlay = el('div', { className: 'term-overlay' });
    this.element = el('div', { className: 'term' }, this.screen, this.overlay);
    this.attempts = 0;
  }

  init({ params, api: panelApi }) {
    this.name = this.constructor.address(params.session);
    this.panel = panelApi;
    this.element.dataset.session = this.name;
    this.overlay.onclick = () => { if (this.state === 'detached') this.fire('dial'); };

    const term = this.term = new Terminal({
      allowProposedApi: true,
      scrollback: 0, // 历史归 tmux 管
      ...termLook(),
      macOptionIsMeta: true,
      macOptionClickForcesSelection: true,
    });
    this.fitter = new FitAddon.FitAddon();
    term.loadAddon(this.fitter);
    term.loadAddon(new WebLinksAddon.WebLinksAddon());
    term.loadAddon(new Unicode11Addon.Unicode11Addon());
    term.unicode.activeVersion = '11';
    term.parser.registerOscHandler(52, onOsc52);
    term.attachCustomKeyEventHandler((event) => this.onKey(event));
    term.onData((text) => this.send(withCtrl(text)));
    term.onResize(() => this.syncSize());
    term.onRender(strike);
    term.open(this.screen);
    try {
      const webgl = new WebglAddon.WebglAddon();
      webgl.onContextLoss(() => webgl.dispose()); // 之后 xterm 自动退回 DOM 渲染
      term.loadAddon(webgl);
    } catch { /* 没有 WebGL，用 DOM 渲染 */ }
    if (this.name.startsWith('tmux:')) [this.grip, this.bar] = [new PaneGrip(this), new StatusBar(this)];
    terms.set(this.name, term);
    panelsByName.set(this.name, this);
    this.session = params.session;
    this.title = params.title ?? '';
    this.key = params.key; // 会话的编号，改名也不变
    this.updateTitle();

    this.enter('connecting', { dial: false });
    this.observer = new ResizeObserver(() => {
      // 拖分隔条时会连着来，攒一下免得 tmux 反复重画
      clearTimeout(this.fitTimer);
      this.fitTimer = setTimeout(() => this.fit(), this.ws ? 50 : 0);
    });
    this.observer.observe(this.screen);
    // 藏在别的标签后面的终端等不到尺寸，借同组正显示的那个的
    this.startTimer = setTimeout(() => this.start(), 300);
    panelApi.onDidActiveChange(({ isActive }) => { if (isActive) this.focus(); });
  }

  // ----- 状态 -----

  fire(event) {
    const next = NEXT[this.state][event];
    if (next) this.enter(next);
  }

  enter(state, { dial = true } = {}) {
    clearTimeout(this.timer);
    this.state = this.element.dataset.state = state;
    this.overlay.hidden = state === 'open' || state === 'ended';
    switch (state) {
      case 'connecting':
        this.say(t`正在连接…`);
        if (dial) this.dial();
        break;
      case 'open':
        this.say('');
        this.attempts = 0;
        this.term.reset(); // tmux 接入后会整屏重画，旧画面和旧模式都不要了
        this.syncSize();
        break;
      case 'retrying':
        this.say(t`连接断了，正在重连…`);
        this.timer = setTimeout(() => this.fire('dial'), Math.min(5000, 500 * 2 ** this.attempts++));
        break;
      case 'detached':
        this.say(t`已经从这个终端断开，它还在后台跑。\n按 Enter 或点一下重新接上`);
        break;
      case 'missing':
        this.say(t`这个终端已经不在了（电脑重启过，或者在别处结束了）`,
          ...this.missingButtons(),
          el('button', { textContent: t`关闭`, onclick: () => this.panel.close() }));
        break;
      case 'ended':
        this.panel.close();
        break;
    }
  }

  say(text, ...buttons) {
    const message = el('span', { textContent: text });
    message.style.whiteSpace = 'pre-line';
    this.overlay.replaceChildren(message, ...(buttons.length ? [el('div', {}, ...buttons)] : []));
  }

  missingButtons() { return []; }

  // title 是旧版另存的显示名，改过一次名就没有了
  get label() { return this.title || this.session; }

  get tabTitle() { return this.label; }
  updateTitle() { this.panel.setTitle(this.tabTitle); }

  setTitle(title) {
    if (title === this.title) return;
    this.title = title;
    this.panel.updateParameters({ title });
    this.updateTitle();
  }

  // 会话改了名（在这里、在别的设备上，或者用命令行），连接照旧，只换称呼
  setSession(session) {
    this.session = session;
    this.name = this.element.dataset.session = this.constructor.address(session);
    this.panel.updateParameters({ session });
    this.updateTitle();
  }

  // ----- 连接 -----

  start() {
    clearTimeout(this.startTimer);
    if (this.ws || this.disposed) return;
    if (!this.visible) {
      const shown = this.panel.group.activePanel?.view.content;
      if (shown?.term) this.term.resize(shown.term.cols, shown.term.rows);
    }
    this.dial();
  }

  dial() {
    const { cols, rows } = this.term;
    const query = new URLSearchParams({ session: this.name, cols, rows, ...this.query });
    const ws = this.ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws?${query}`);
    ws.binaryType = 'arraybuffer';
    this.sentSize = `${cols}x${rows}`;
    this.timer = setTimeout(() => ws.close(), CONNECT_TIMEOUT);
    let unacked = 0;
    let opened = false;
    ws.onopen = () => { opened = true; };
    ws.onmessage = ({ data }) => {
      if (ws !== this.ws) return;
      this.receive(data, (bytes) => {
        unacked += bytes;
        if (unacked < ACK_EVERY || ws.readyState !== WebSocket.OPEN) return;
        ws.send(JSON.stringify({ type: 'ack', bytes: unacked }));
        unacked = 0;
      });
    };
    ws.onclose = ({ code }) => {
      if (ws !== this.ws) return;
      this.fire(CLOSE_EVENT[code] ?? 'drop');
      if (!opened) api('GET', '/api/sessions').catch(() => {}); // WebSocket 看不到 401，问一下是不是登录过期了
    };
  }

  receive(data, ack) {
    this.fire('open'); // 有画面了才算接上，不是握手完就算
    this.term.write(new Uint8Array(data), () => ack(data.byteLength));
  }

  send(text) {
    if (this.state !== 'open') return;
    const bytes = new TextEncoder().encode(text);
    for (let i = 0; i < bytes.length; i += INPUT_CHUNK) this.ws.send(bytes.subarray(i, i + INPUT_CHUNK));
  }

  // 网络恢复或页面重新可见时：在等重连的马上连；看着还通的发个空消息，断了的话能马上发现
  nudge() {
    if (this.state === 'retrying') this.fire('dial');
    else if (this.state === 'open') this.ws.send('{"type":"ack","bytes":0}');
  }

  // ----- 尺寸和焦点 -----

  get visible() {
    return this.screen.offsetWidth > 0 && this.screen.offsetHeight > 0;
  }

  restyle() {
    Object.assign(this.term.options, termLook());
    this.fit();
    this.bar?.look(true);
  }

  fit() {
    if (!this.visible) return;
    const size = this.measure();
    if (size) this.term.resize(size.cols, size.rows);
    this.start();
  }

  measure() { return this.fitter.proposeDimensions(); }

  syncSize() {
    const { cols, rows } = this.term;
    const size = `${cols}x${rows}`;
    if (this.state !== 'open' || size === this.sentSize) return;
    this.sentSize = size;
    this.ws.send(JSON.stringify({ type: 'resize', cols, rows }));
  }

  // dockview 在下一帧才把刚激活的面板显示出来，点标签时焦点也会先落到标签上
  focus() {
    requestAnimationFrame(() => { if (this.panel.isActive && !typingElsewhere()) this.term.focus(); });
  }

  onKey(event) {
    if (this.state === 'detached' && event.key === 'Enter' && event.type === 'keydown') {
      event.preventDefault();
      this.fire('dial');
      return false;
    }
    const action = keyAction(event, this.term);
    if (!action) return true;
    // 粘贴不拦：浏览器接着会发 paste 事件，xterm 自己处理（带 bracketed paste）
    if (event.type !== 'keydown' || action === 'paste') return false;
    event.preventDefault();
    if (action === 'newline') this.send('\x1b\r');
    if (action === 'copy' && this.term.hasSelection()) {
      copyText(this.term.getSelection());
      this.term.clearSelection();
    }
    return false;
  }

  dispose() {
    this.disposed = true;
    if (finder.view === this) finder.close();
    clearTimeout(this.timer);
    clearTimeout(this.fitTimer);
    clearTimeout(this.startTimer);
    this.observer.disconnect();
    const ws = this.ws;
    this.ws = null;
    ws?.close();
    terms.delete(this.name);
    panelsByName.delete(this.name);
    this.term.dispose();
  }
}
