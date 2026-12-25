'use strict';

// 卡片终端：一条命令一张卡片，底下是输入框。
//
// 服务端送来两路数据：
//   屏幕  和普通终端一样，交给 xterm。全屏程序（vim、Claude Code）就直接显示它，按键也都从它走。
//   录像  shell 的原始输出，里面有 shell.bash 埋的记号（ESC]7337;…BEL），照着切成卡片。
//
// mode 决定眼前是什么：
//   idle    等你输入，焦点在输入框
//   stream  命令在跑，输出实时进卡片，按键直接发给程序
//   full    程序要用整个屏幕，显示 xterm

const MARK = '\x1b]7337;';
const FULLSCREEN_MODES = new Set([1, 47, 1000, 1002, 1003, 1047, 1049, 2004]); // 程序开了这些，说明它要自己管屏幕和键盘
const OUTPUT_LINES = 5000;
const FOLD_SHOW = 0.6; // 折起来以后留下折叠行数的几成
const MAX_CARDS = 200;
const CARD_MARGINS = 56; // 卡片区两边的 12 + 卡片的边框 1 和内边距 15，左右各一份，和 style.css 对应
const SHOW_RUNNING_AFTER = 200; // 毫秒。ls 这种一闪而过的不切换界面

const fromBase64 = (text) => new TextDecoder().decode(Uint8Array.from(atob(text), (c) => c.charCodeAt(0)));
const shortPath = (path) => path.replace(/^\/home\/[^/]+(?=\/|$)/, '~');

// t1、t2 这种是自动的名字，显示所在的文件夹更有用
const isAuto = (name) => /^t\d+$/.test(name);
const folderName = (cwd) => shortPath(cwd).split('/').at(-1) || '/';
// 几个终端在同名的文件夹里，就带上编号，不然分不清。返回编号，不用带就是 ''
function twinNumber(name, cwd) {
  if (!isAuto(name)) return '';
  const twin = sessions.some((s) => s.own && s.name !== name && isAuto(s.name) && !s.title && !doomed.has(s.name)
    && folderName(panelsByName.get(s.name)?.cwd || s.cwd) === folderName(cwd));
  return twin ? name.slice(1) : '';
}
const ownLabel = (name, cwd) => isAuto(name) ? [folderName(cwd), twinNumber(name, cwd)].filter(Boolean).join(' ') : name;

function duration(seconds) {
  if (seconds < 0.1) return '';
  if (seconds < 10) return t`${seconds.toFixed(1)} 秒`;
  if (seconds < 60) return t`${Math.round(seconds)} 秒`;
  if (seconds < 3600) return t`${Math.floor(seconds / 60)} 分 ${Math.round(seconds % 60)} 秒`;
  return t`${Math.floor(seconds / 3600)} 小时 ${Math.floor(seconds % 3600 / 60)} 分`;
}

// ---------- 把终端输出变成网页文字 ----------

// 用一个不显示的 xterm 解释控制字符（进度条、覆盖重写都对），再把它的格子读成 HTML
function outputTerminal(cols) {
  const term = new Terminal({ cols, rows: 50, scrollback: OUTPUT_LINES, allowProposedApi: true });
  term.loadAddon(new Unicode11Addon.Unicode11Addon());
  term.unicode.activeVersion = '11';
  return term;
}

const LEVELS = [0, 95, 135, 175, 215, 255];
function paletteColor(n) {
  if (n < 16) return `var(--ansi${n})`;
  if (n >= 232) return legible([8 + (n - 232) * 10, 8 + (n - 232) * 10, 8 + (n - 232) * 10]);
  return legible([LEVELS[Math.floor((n - 16) / 36)], LEVELS[Math.floor((n - 16) / 6) % 6], LEVELS[(n - 16) % 6]]);
}

function luminance(rgb) {
  const [r, g, b] = rgb.map((v) => (v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

// 很多程序按深色背景配色，浅色主题下把太浅的字压深到看得清。两种都写上，切主题时旧卡片跟着变
function legible(rgb) {
  let dark = rgb;
  for (let i = 0; i < 20 && luminance(dark) > 0.18; i++) dark = dark.map((v) => v * 0.88);
  const css = (color) => `rgb(${color.map(Math.round).join(' ')})`;
  return `light-dark(${css(dark)}, ${css(rgb)})`;
}

function cellStyle(cell) {
  const rgb = (n) => [n >> 16, n >> 8 & 255, n & 255];
  let color = cell.isFgPalette() ? paletteColor(cell.getFgColor()) : cell.isFgRGB() ? legible(rgb(cell.getFgColor())) : '';
  let back = cell.isBgPalette() ? (cell.getBgColor() < 16 ? `var(--ansi${cell.getBgColor()})` : `rgb(${paletteRaw(cell.getBgColor())})`)
    : cell.isBgRGB() ? `rgb(${rgb(cell.getBgColor()).join(' ')})` : '';
  if (cell.isInverse()) [color, back] = [back || 'var(--term)', color || 'var(--text)'];
  else if (back && !color) color = 'inherit';
  return [color && `color:${color}`, back && `background:${back}`, cell.isBold() && 'font-weight:700', cell.isDim() && 'opacity:.65',
    cell.isItalic() && 'font-style:italic', cell.isUnderline() && 'text-decoration:underline', cell.isStrikethrough() && 'text-decoration:line-through']
    .filter(Boolean).join(';');
}

function paletteRaw(n) {
  if (n >= 232) return Array(3).fill(8 + (n - 232) * 10).join(' ');
  return [LEVELS[Math.floor((n - 16) / 36)], LEVELS[Math.floor((n - 16) / 6) % 6], LEVELS[(n - 16) % 6]].join(' ');
}

// 终端的行 → 逻辑行（自动折行的接回一行）；去掉结尾的空行
function readLines(term) {
  const buffer = term.buffer.normal;
  const groups = [];
  for (let y = 0; y < buffer.length; y++) {
    const line = buffer.getLine(y);
    if (line.isWrapped && groups.length) groups.at(-1).push(line);
    else groups.push([line]);
  }
  while (groups.length && groups.at(-1).every((line) => !line.translateToString(true))) groups.pop();
  return groups;
}

const lineText = (group) => group.map((line, i) => line.translateToString(i === group.length - 1)).join('');

function lineNode(group) {
  const node = el('div', { className: 'line' });
  const width = lineText(group).trimEnd().length;
  let run = '', style = '', written = 0, cell;
  const flush = () => {
    if (!run) return;
    if (style) { const span = el('span', { textContent: run }); span.style.cssText = style; node.append(span); }
    else node.append(run);
    run = '';
  };
  for (const line of group) {
    for (let x = 0; x < line.length; x++) {
      cell = line.getCell(x, cell);
      if (!cell.getWidth()) continue; // 宽字符的后半格
      const chars = cell.getChars() || ' ';
      const next = [cell.isAttributeDefault() ? '' : cellStyle(cell), cell.getWidth() === 2 && 'letter-spacing:calc(2ch - var(--wide))'].filter(Boolean).join(';');
      if (written >= width && !/background/.test(next)) continue;
      if (next !== style) { flush(); style = next; }
      run += chars;
      written += chars.length;
    }
  }
  flush();
  linkify(node);
  if (!node.firstChild) node.append('\n');
  return node;
}

function linkify(node) {
  for (const child of [...node.childNodes]) {
    if (child.nodeType !== Node.TEXT_NODE) { linkify(child); continue; }
    const parts = child.data.split(/(https?:\/\/[^\s"'<>，。）]+[^\s"'<>，。）.,;:!?)\]])/);
    if (parts.length > 1) {
      child.replaceWith(...parts.map((part, i) => i % 2 ? el('a', { href: part, target: '_blank', rel: 'noopener', textContent: part }) : part));
    }
  }
}

// ---------- 一张卡片 ----------

const REBOOTED = -1; // 不是真的退出码：跑到一半电脑重启了

class Card {
  constructor(command, started, cols, actions) {
    this.command = command;
    this.started = started;
    this.term = outputTerminal(cols);
    this.fullscreen = false;
    this.term.parser.registerCsiHandler({ prefix: '?', final: 'h' }, (params) => {
      if (params.some((p) => FULLSCREEN_MODES.has(p))) this.fullscreen = true;
      return false;
    });
    this.meta = el('span', { className: 'meta' });
    this.output = el('div', { className: 'output' });
    this.title = el('code', { className: 'command' });
    this.setCommand(command);
    const button = (text, title, onclick) => el('button', { textContent: text, title, onclick });
    this.element = el('article', { className: 'card' },
      el('header', {}, el('span', { className: 'mark' }), this.title, this.meta,
        el('time', { className: 'when', textContent: new Date(started * 1000).toLocaleTimeString(document.documentElement.lang, { hour: '2-digit', minute: '2-digit', hour12: false }) }),
        el('span', { className: 'actions' },
          button(t`复制输出`, t`把这条命令的输出复制走`, () => copyText(this.text)),
          button(t`再来一次`, t`把这条命令放进输入框`, () => actions.reuse(this.command)),
          el('button', { title: t`存进常用命令`, className: 'keep', onclick: () => addSnippet(this.command) }, icon('star')))),
      this.output);
    this.element.dataset.state = 'running';
  }

  setCommand(command) {
    this.command = command;
    const [, first, rest] = command.match(/^(\s*\S*)([^]*)$/);
    this.title.replaceChildren(el('b', { textContent: first }), rest);
  }

  write(bytes, done) {
    this.term.write(bytes, () => {
      done();
      this.renderTimer ??= setTimeout(() => { this.renderTimer = null; this.render(); }, 50);
    });
  }

  tick(now) {
    this.meta.textContent = duration(now - this.started);
  }

  finish(status, ended) {
    this.ended = ended;
    this.element.dataset.state = status === 0 ? 'ok' : 'failed';
    const took = duration(ended - this.started);
    // 130 是 Ctrl+C，算你自己停的，不标红
    if (status === 130 || status === REBOOTED) this.element.dataset.state = 'stopped';
    this.meta.textContent = [status === REBOOTED ? t`电脑重启，中断了` : status === 130 ? t`已停止` : status ? t`失败，退出码 ${status}` : '', status !== REBOOTED && took].filter(Boolean).join(' · ');
    this.meta.title = new Date(ended * 1000).toLocaleString(document.documentElement.lang);
    this.term.write('', () => { this.render(); this.close(); });
  }

  render() {
    if (!this.term) return;
    const groups = readLines(this.term);
    this.text = groups.map((group) => lineText(group).trimEnd()).join('\n');
    const running = !this.ended;
    const limit = Number(prefs.fold), keep = Math.round(limit * FOLD_SHOW);
    const folded = !this.unfolded && limit > 0 && groups.length > limit;
    const shown = folded ? groups.slice(-keep) : running ? groups.slice(-400) : groups;
    const nodes = shown.map(lineNode);
    if (folded) {
      const button = el('button', { className: 'fold', textContent: t`前面还有 ${groups.length - keep} 行，全部展开`, onclick: () => { this.unfolded = true; this.showAll(groups); } });
      nodes.unshift(button);
    }
    this.output.replaceChildren(...nodes);
    this.onrender?.();
  }

  // 展开时终端可能已经收掉了，所以直接用当时读到的行
  showAll(groups) {
    this.output.replaceChildren(...(this.term ? readLines(this.term) : groups).map(lineNode));
  }

  close() {
    clearTimeout(this.renderTimer);
    const { term } = this;
    this.term = null;
    if (this.unfolded || !this.output.querySelector('.fold')) term.dispose();
    else this.keep = term; // 折叠着的要留着，展开时还得读
  }

  dispose() {
    if (this.term) this.close();
    this.keep?.dispose();
  }
}

// ---------- 整个终端 ----------

class CardView extends TermView {
  static address(session) { return session; }

  query = { view: 'cards' };

  constructor() {
    super();
    this.deck = el('div', { className: 'deck', onscroll: () => { this.sticky = this.atEnd(); } });
    this.sticky = true; // 停在最底下时跟着新输出走；翻上去看就不打扰
    this.composer = new Composer(this);
    this.element.classList.add('cards');
    this.element.append(this.deck, this.composer.element);
    this.element.append(this.overlay); // 盖在最上面
    this.setMode('idle');
    // 点空白处就能接着打字；正在选字时别抢焦点
    this.element.addEventListener('mouseup', ({ target }) => {
      if (this.mode !== 'full' && !target.closest('button, a, textarea') && getSelection().isCollapsed) this.focus();
    });
  }

  init(parameters) {
    this.cwd = parameters.params.cwd ?? '';
    super.init(parameters);
    this.startReplay();
    this.updateTitle();
    this.ticker = setInterval(() => {
      if (this.card && this.live) { this.card.tick(this.now()); this.composer.tick(this.card); }
    }, 1000);
  }

  missingButtons() {
    return [el('button', { textContent: t`重新打开`, onclick: () => this.recreate() })];
  }

  async recreate() {
    try {
      await api('POST', '/api/sessions', { name: this.name, cwd: this.cwd });
    } catch (error) {
      if (error.status !== 409) return toastError(error); // 409：别处已经重新开了，直接接上
    }
    this.fire('dial');
    this.focus();
  }

  // ----- 两路数据 -----

  enter(state, options) {
    if (state === 'connecting') this.startReplay();
    super.enter(state, options);
  }

  receive(data, ack) {
    if (typeof data === 'string') return data === 'live' ? this.replayDone() : this.skipped();
    const bytes = new Uint8Array(data, 1);
    if (new Uint8Array(data, 0, 1)[0] === 0) {
      this.fire('open');
      this.term.write(bytes, () => ack(bytes.length));
    } else {
      this.readLog(bytes, () => ack(bytes.length));
    }
  }

  // 每次接上都从录像重建。先在台下拼好，历史放完再一次换上来，不会闪
  startReplay() {
    this.live = false;
    this.pending = '';
    this.phase = null; // null：还没遇到第一个记号；prompt / typing / output
    this.cards?.forEach((card) => { if (!card.element.isConnected) card.dispose(); });
    this.oldCards = this.cards;
    this.cards = [];
    this.card = null;
    this.stage = el('div', { className: 'stage' });
  }

  replayDone() {
    const swap = () => {
      this.live = true;
      this.deck.replaceChildren(this.stage);
      this.oldCards?.forEach((card) => card.dispose());
      this.oldCards = null;
      this.updateMode();
      this.scrollToEnd();
    };
    // 等最后一张卡片画完再换
    const last = this.cards.at(-1);
    if (last?.term) last.term.write('', () => { last.render(); swap(); });
    else swap();
  }

  skipped() {
    this.pending = '';
    this.card?.write(`\r\n\x1b[2m${t`（输出太快，中间跳过了一段）`}\x1b[0m\r\n`, () => {});
  }

  readLog(bytes, done) {
    // 按 latin1 当字符串找记号，字节原样保留；跨两包的记号留到下一包
    let text = this.pending;
    for (let i = 0; i < bytes.length; i += 8192) text += String.fromCharCode(...bytes.subarray(i, i + 8192));
    this.pending = '';
    let waiting = 1;
    const finish = () => { if (!--waiting) done(); };
    while (text) {
      const at = text.indexOf(MARK);
      if (at < 0) {
        const tail = text.lastIndexOf('\x1b');
        const partial = tail >= 0 && MARK.startsWith(text.slice(tail)) ? tail : text.length;
        this.pending = text.slice(partial);
        if (partial) { waiting++; this.piece(text.slice(0, partial), finish); }
        break;
      }
      if (at) { waiting++; this.piece(text.slice(0, at), finish); }
      const end = text.indexOf('\x07', at);
      if (end < 0) { this.pending = text.slice(at); break; }
      this.mark(...text.slice(at + MARK.length, end).split(';'));
      text = text.slice(end + 1);
    }
    finish();
  }

  piece(text, done) {
    if (this.phase === 'prompt') this.prompt += text;
    if (this.phase === 'typing') this.typed += text;
    if (this.phase !== 'output' || !this.card) return done();
    const { card } = this;
    card.write(Uint8Array.from(text, (c) => c.charCodeAt(0)), () => {
      if (card === this.card && card.fullscreen && this.live) this.updateMode();
      done();
    });
  }

  mark(kind, ...args) {
    if (kind === 'P') {
      const [status, time, cwd, branch] = args;
      this.phase = 'prompt';
      this.prompt = '';
      this.cwd = fromBase64(cwd);
      this.branch = fromBase64(branch);
      this.card?.finish(Number(status), Number(time));
      this.card = null;
      this.composer.showPlace(this.cwd, this.branch);
      if (this.live) this.panel.updateParameters({ session: this.name, cwd: this.cwd }); // 记进布局，重启后在原来的目录重开
    } else if (kind === 'R') { // 重启后开回来的，前面是重启以前的，见 revive.py
      this.card?.finish(REBOOTED, Number(args[0]));
      this.card = null;
      this.phase = null;
      this.stage.append(el('p', { className: 'reboot', textContent: t`电脑重启过，上面是之前的` }));
    } else if (kind === 'I') {
      this.phase = 'typing';
      this.typed = '';
    } else if (kind === 'C') {
      const [time, fresh, command] = args;
      this.begin(Number(time), fromBase64(command), fresh === 'same');
    }
    if (this.live) this.updateMode();
  }

  begin(time, command, same) {
    this.phase = 'output';
    this.clockSkew = this.live ? Date.now() / 1000 - time : this.clockSkew ?? 0;
    if (/^\s*(clear|reset)\s*$/.test(command)) {
      this.cards.forEach((card) => card.dispose());
      this.cards = [];
      this.stage.replaceChildren();
      this.card = null;
      return;
    }
    const card = this.card = new Card(command || '…', time, this.term.cols, { reuse: (text) => { this.composer.set(text); this.focus(); } });
    if (same) this.commandFromEcho(card);
    card.onrender = () => { if (this.live && this.sticky) this.scrollToEnd(); };
    this.cards.push(card);
    this.stage.append(card.element);
    while (this.cards.length > MAX_CARDS) {
      const old = this.cards.shift();
      old.dispose();
      old.element.remove();
    }
    if (this.live && this.sticky) this.scrollToEnd();
  }

  // 历史没变：要么和上一条一样（名字已经对了），要么空格开头故意不进历史，那就从敲字时的回显里读
  commandFromEcho(card) {
    const term = outputTerminal(this.term.cols);
    const bytes = (text) => Uint8Array.from(text, (c) => c.charCodeAt(0));
    let x, y;
    term.write(bytes(this.prompt), () => { x = term.buffer.active.cursorX; y = term.buffer.active.baseY + term.buffer.active.cursorY; });
    term.write(bytes(this.typed), () => {
      let typed = term.buffer.active.getLine(y).translateToString(true, x);
      for (let line; (line = term.buffer.active.getLine(++y));) typed += (line.isWrapped ? '' : '\n') + line.translateToString(true);
      if (/^\s*$/.test(card.command) || typed.startsWith(' ')) card.setCommand(typed.trim() || '…');
      term.dispose();
      this.updateTitle();
    });
  }

  now() { return Date.now() / 1000 - (this.clockSkew ?? 0); }

  // ----- 眼前是什么 -----

  updateMode() {
    clearTimeout(this.modeTimer);
    this.updateTitle();
    if (this.raw) return this.setMode('full');
    if (!this.card && this.phase !== 'output') return this.setMode('idle');
    if (this.card?.fullscreen) return this.setMode('full');
    this.modeTimer = setTimeout(() => this.setMode('stream'), SHOW_RUNNING_AFTER);
  }

  setMode(mode) {
    if (mode === this.mode) return;
    const hadFocus = this.element.contains(document.activeElement) || document.activeElement === document.body;
    this.mode = this.element.dataset.mode = mode;
    this.composer.setMode(mode, this.card);
    if (finder.view === this) finder.search('new'); // 找的地方换了
    if (hadFocus && this.panel?.isActive) this.focusNow(); // 不等下一帧，不然这一下敲的字会丢
    if (this.live && this.sticky) this.scrollToEnd();
    if (this.panel) renderSide();
  }

  toggleRaw() {
    this.raw = !this.raw;
    this.updateMode();
    this.focus();
  }

  get label() { return this.title || ownLabel(this.name, this.cwd); }
  get running() { return this.live && this.card ? this.card.command.trim().split(/\s+/)[0] : ''; }

  get tabTitle() { return this.running ? `${this.label} · ${this.running}` : this.label; }

  updateTitle() {
    super.updateTitle();
    renderSide();
  }

  focus() {
    requestAnimationFrame(() => { if (this.panel.isActive && !typingElsewhere()) this.focusNow(); });
  }

  focusNow() {
    if (this.mode === 'idle') this.composer.input.focus({ preventScroll: true });
    else this.term.focus();
  }

  fit() {
    super.fit();
    if (this.live && this.sticky) this.scrollToEnd();
  }

  // xterm 画字时把格子宽度取整，网页排版不取整。按两者里更宽的算列数，程序排满的一行在卡片里才不会折
  measure() {
    const size = super.measure();
    if (!size) return size;
    const probe = el('span', { textContent: '0'.repeat(100), className: 'probe' });
    this.deck.append(probe);
    const cols = Math.floor((this.deck.clientWidth - CARD_MARGINS) / (probe.getBoundingClientRect().width / 100));
    probe.remove();
    this.element.style.setProperty('--gutter', `${this.deck.offsetWidth - this.deck.clientWidth}px`); // 滚动条占的宽度，输入框跟着让开
    return { rows: size.rows, cols: Math.max(2, Math.min(size.cols, cols)) };
  }

  atEnd() { return this.deck.scrollHeight - this.deck.scrollTop - this.deck.clientHeight < 80; }
  scrollToEnd() { this.deck.scrollTop = this.deck.scrollHeight; }

  // ----- 输入框交上来的 -----

  run(command) {
    if (this.state !== 'open') return toast(t`还没连上，稍等`);
    this.sticky = true;
    this.scrollToEnd();
    // 先清掉 shell 那行可能剩下的字；按粘贴送进去，多行和 Tab 都不会被 shell 当成编辑键
    this.send(`\x05\x15\x1b[200~${command}\x1b[201~\r`);
  }

  dispose() {
    clearInterval(this.ticker);
    clearTimeout(this.modeTimer);
    super.dispose();
    this.cards.forEach((card) => card.dispose());
  }
}

// ---------- 输入框 ----------

class Composer {
  constructor(view) {
    this.view = view;
    this.place = el('span', { className: 'place' });
    this.branch = el('span', { className: 'branch' });
    this.status = el('span', { className: 'status' });
    this.input = el('textarea', { rows: 1, placeholder: t`输入命令，回车运行`, spellcheck: false, autocapitalize: 'off', autocomplete: 'off' });
    this.input.setAttribute('aria-label', t`命令`);
    this.list = el('div', { className: 'suggest', hidden: true });
    this.stop = el('button', { className: 'stop', textContent: t`停止`, title: t`相当于按 Ctrl+C`, onclick: () => { view.send('\x03'); view.focus(); } });
    this.rawButton = el('button', { className: 'raw', onclick: () => view.toggleRaw() });
    this.element = el('div', { className: 'composer' }, this.list,
      el('div', { className: 'info' }, this.place, this.branch, this.status, this.stop, this.rawButton),
      el('div', { className: 'entry' }, el('span', { className: 'prompt', textContent: '❯' }), this.input));
    this.input.oninput = () => { this.resize(); this.closeList(); this.browsing = null; };
    this.input.onkeydown = (event) => this.onKey(event);
    this.input.onblur = () => this.closeList();
  }

  showPlace(cwd, branch) {
    this.place.textContent = shortPath(cwd);
    this.place.title = cwd;
    this.branch.textContent = branch;
    this.branch.hidden = !branch;
  }

  setMode(mode, card) {
    this.closeList();
    this.rawButton.textContent = this.view.raw ? t`回到卡片` : t`原样显示`;
    this.rawButton.title = this.view.raw ? '' : t`显示传统终端的画面`;
    if (card) this.tick(card);
    else this.status.textContent = '';
  }

  tick(card) {
    this.status.textContent = [t`正在运行`, duration(this.view.now() - card.started), t`按键会直接发给它`].filter(Boolean).join(' · ');
  }

  set(text) {
    this.input.value = text;
    this.input.setSelectionRange(text.length, text.length);
    this.resize();
  }

  resize() {
    this.input.style.height = 'auto';
    this.input.style.height = `${this.input.scrollHeight}px`;
  }

  onKey(event) {
    if (event.isComposing || event.keyCode === 229) return; // 输入法正在拼字，回车是选词
    const { key, ctrlKey, shiftKey, altKey, metaKey } = event;
    const plain = !ctrlKey && !altKey && !metaKey;
    const { input } = this;
    const handled = () => { event.preventDefault(); return true; };
    if (!this.list.hidden) {
      if (key === 'Escape') return handled() && this.closeList();
      if (key === 'Tab' || key === 'ArrowDown') return handled() && this.pick(this.picked + (shiftKey ? -1 : 1));
      if (key === 'ArrowUp') return handled() && this.pick(this.picked - 1);
      if (key === 'Enter' && plain) return handled() && this.accept();
    }
    if (key === 'Enter' && plain && !shiftKey) {
      handled();
      const command = input.value.trimEnd();
      if (!command.trim()) return;
      this.view.run(command);
      this.set('');
      this.browsing = null;
      recent?.push(command);
    } else if (key === 'Tab' && plain && !shiftKey) {
      handled();
      this.complete();
    } else if (key === 'ArrowUp' && plain && !input.value.slice(0, input.selectionStart).includes('\n')) {
      handled();
      this.browse(-1);
    } else if (key === 'ArrowDown' && plain && !input.value.slice(input.selectionEnd).includes('\n')) {
      handled();
      this.browse(1);
    } else if (ctrlKey && key === 'c' && input.selectionStart === input.selectionEnd) {
      handled();
      this.set('');
    } else if (ctrlKey && key === 'l') {
      handled();
      this.view.run('clear');
    } else if (ctrlKey && key === 'd' && !input.value) {
      handled();
      this.view.send('\x04');
    }
  }

  // ↑↓ 翻历史；已经打了几个字的话，只翻以它开头的
  async browse(step) {
    recent ??= await api('GET', '/api/history').catch(() => []);
    this.browsing ??= { prefix: this.input.value, at: recent.length };
    const { prefix } = this.browsing;
    let { at } = this.browsing;
    do at += step; while (at >= 0 && at < recent.length && (!recent[at].startsWith(prefix) || recent[at] === this.input.value));
    if (at < 0) return;
    this.browsing.at = Math.min(at, recent.length);
    this.set(at >= recent.length ? prefix : recent[at]);
  }

  async complete() {
    const { input } = this;
    const text = input.value.slice(0, input.selectionStart);
    let found;
    try {
      found = await api('GET', `/api/complete?${new URLSearchParams({ session: this.view.name, text })}`);
    } catch (error) {
      return toastError(error);
    }
    if (input.value.slice(0, input.selectionStart) !== text || !found.items.length) return; // 等的时候又打了字
    this.start = found.start;
    const typed = text.slice(found.start);
    let common = found.items[0];
    for (const item of found.items) while (!item.toLowerCase().startsWith(common.toLowerCase())) common = common.slice(0, -1);
    if (found.items.length === 1) return this.replaceWord(common + (common.endsWith('/') ? '' : ' '));
    if (common.length > typed.length) this.replaceWord(common);
    this.items = found.items;
    this.list.replaceChildren(...found.items.map((item, i) => el('button', {
      textContent: item.replace(/^.*\/(?=.)/, ''), tabIndex: -1, onpointerdown: (event) => { event.preventDefault(); this.pick(i); this.accept(); },
    })));
    this.list.hidden = false;
    this.pick(0);
  }

  pick(i) {
    this.picked = (i + this.items.length) % this.items.length;
    [...this.list.children].forEach((node, n) => node.classList.toggle('on', n === this.picked));
    this.list.children[this.picked].scrollIntoView({ block: 'nearest' });
  }

  accept() {
    const item = this.items[this.picked];
    this.closeList();
    this.replaceWord(item + (item.endsWith('/') ? '' : ' '));
  }

  replaceWord(word) {
    const { input } = this;
    const after = input.value.slice(input.selectionStart);
    input.value = input.value.slice(0, this.start) + word + after;
    input.setSelectionRange(this.start + word.length, this.start + word.length);
    this.resize();
  }

  // 在光标处插进一个词，和前后的字隔开
  insert(word) {
    const { input } = this;
    const [before, after] = [input.value.slice(0, input.selectionStart), input.value.slice(input.selectionEnd)];
    const text = `${before}${before && !/\s$/.test(before) ? ' ' : ''}${word} `;
    input.value = text + after.trimStart();
    input.setSelectionRange(text.length, text.length);
    this.resize();
  }

  closeList() { this.list.hidden = true; }
}

let recent = null; // 命令历史，旧的在前，所有终端共用
