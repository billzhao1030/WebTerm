'use strict';

// 你自己 tmux 那条状态栏的皮肤，和在上面跑的小动物。
// 不动 tmux 的设置：它照样画它的，这里读出那一行写了什么，在上面盖一条好看的。认不出来就让开，露出原来的，
// 比如你自己改过它的样子，或者 tmux 正在那一行问你 y/n。
// 要省资源：那一行变了才重画。小动物在终端有输出时才跑，安静了就停；看不见的时候什么都不做。

// ---------- 读懂那一行 ----------

// `[Misc] 0:bash* 1:vim-      "标题" 15:58 26-Dec-26` → 各个窗口和它在第几格，右边的字，中间空着的那一段
function readStatus(line, cols) {
  let text = '';
  const columns = []; // 第几个字 → 第几格。汉字占两格
  for (let column = 0; column < cols; column++) {
    const cell = line?.getCell(column);
    if (!cell?.getWidth()) continue;
    const chars = cell.getChars() || ' ';
    for (let i = 0; i < chars.length; i++) columns.push(column);
    text += chars;
  }
  columns.push(cols);
  const LEFT = 10; // tmux 默认只给左边这么多格，名字长了就切掉
  const start = text.match(/^\[[^:]*?\] (?=\d+:)/)?.[0].length ?? (text[0] === '[' ? columns.indexOf(LEFT) : -1);
  if (start < 0 || !/^\d+:/.test(text.slice(start))) return null;
  const right = text.slice(start).match(/ "(.*)" (\d\d:\d\d) (\S+)\s*$/) ?? text.slice(start).match(/\s{3,}(\S.*?)\s*$/);
  const end = start + (right?.index ?? text.length);
  const windows = [...text.slice(start, end).matchAll(/(\d+):(.*?)([*#!~MZ-]*)(?=\s*$|\s+\d+:)/g)].map((found) => {
    const [whole, index, name, flags] = found;
    const at = start + found.index;
    return { index, name, zoomed: flags.includes('Z'), ringing: /[#!]/.test(flags), current: flags.includes('*'), from: columns[at], to: columns[at + whole.length] };
  });
  if (!windows.some(({ current }) => current)) return null;
  const [, title, time, date] = right ?? [];
  return { text, windows, title, time, date, from: windows.at(-1).to, to: columns[Math.min(end + 1, text.length)] };
}

// ---------- 小动物 ----------

// 让一个节点显示一张图里的第几个姿势
function showPet(node, sheet, frame) {
  const { width, height, count, pixelated } = sheet;
  const paint = () => { if (node.sheet === sheet) node.style.backgroundImage = `url("${sheet.url}")`; };
  node.sheet = sheet;
  Object.assign(node.style, { width: `${width}px`, height: `${height}px`, backgroundSize: `${width * count}px ${height}px`, backgroundPositionX: `${-frame * width}px`, imageRendering: pixelated ? 'pixelated' : '' });
  if (sheet.url) paint(); else sheet.ready.then(paint);
}

const petFace = (kind) => {
  const face = el('span', { className: 'pet-face' });
  showPet(face, petSheet(kind, 24), 2);
  return face;
};

const PACE = 180; // 一倍速的时候，多少毫秒挪一下。挪两下才换一次腿，这样慢，又不一顿一顿的
const HOP = 2900; // 高兴多久
const TYPE_PAUSE = 500; // 两下之间停这么久，手就放下来
const TYPE = 2500; // 你停手多久，它才收起电脑
const calm = matchMedia('(prefers-reduced-motion: reduce)'); // 系统里关了动画的，就只站着和睡
const pets = new Set();
document.addEventListener('visibilitychange', () => { if (!document.hidden) pets.forEach((pet) => pet.wake()); });

class Pet {
  constructor(home) {
    this.home = home;
    this.element = el('div', { className: 'pet', title: t`摸一下` });
    this.element.onmousedown = (event) => { event.preventDefault(); event.stopPropagation(); this.hop(); };
    this.beats = [];
    this.busyUntil = this.hopUntil = this.typedAt = -Infinity;
    [this.x, this.way, this.step] = [0, 1, 0];
    pets.add(this);
  }

  // 和栏一样高，或者再大几倍。能走动的那一段从 from 到 to 像素，放不下就不出来
  place([from, to]) {
    this.element.hidden = prefs.pet === 'none';
    if (this.element.hidden) return;
    this.sheet = petSheet(prefs.pet, Math.round((this.home.clientHeight - 2) * prefs.petSize));
    [this.from, this.to] = [from + 4, to - this.sheet.width - 4];
    this.element.hidden = this.to < this.from;
    if (this.element.hidden) return;
    showPet(this.element, this.sheet, this.sheet.stand[0]);
    if (!this.element.parentNode) this.home.append(this.element);
    this.wake();
  }

  // 终端有了新输出。两秒多里连着来四次才算在忙，状态栏上的钟走一下不算
  beat() {
    const now = performance.now();
    if (now < this.typedAt + TYPE) return; // 是你打的字，不是程序在忙
    this.beats.push(now);
    if (this.beats.length > 4) this.beats.shift();
    if (this.beats.length < 4 || now - this.beats[0] > 2500) return;
    if (now > this.busyUntil) this.since = now;
    this.busyUntil = now + 1500;
    this.wake();
  }

  hop() {
    this.hopUntil = performance.now() + HOP;
    this.wake();
  }

  // 你按了一下键，它也敲一下
  type(strokes) {
    if (!this.sheet?.type || !prefs.petTypes || calm.matches) return;
    this.typedAt = performance.now();
    this.strokes = strokes;
    this.wake();
  }

  wake() {
    clearTimeout(this.timer);
    this.tick();
  }

  tick() {
    if (!this.element.isConnected) return void pets.delete(this);
    pets.add(this);
    if (document.hidden || this.element.hidden || !this.element.offsetParent) return; // 再看得见的时候会有人叫醒它
    const now = performance.now();
    if (this.since && now > this.busyUntil) { // 忙了十秒以上，忙完了高兴一下
      if (this.busyUntil - this.since > 10000) this.hopUntil = now + HOP;
      this.since = 0;
    }
    const idle = now - this.typedAt;
    const quiet = now - Math.max(this.busyUntil, this.hopUntil, this.typedAt + TYPE);
    const pose = quiet > 20000 ? 'sleep' : quiet > 0 || calm.matches ? 'stand' : now < this.hopUntil ? 'hop' : idle < TYPE ? 'type' : 'run';
    this.step++;
    const beat = PACE / Math.min(1.5, Math.max(0.6, prefs.petSpeed)); // 换一步要多久。再快就靠步子迈大，不多费 CPU
    if (pose === 'run') {
      if (this.x >= this.to) this.way = -1;
      if (this.x <= this.from) this.way = 1;
      this.x += this.sheet.height / 2640 * prefs.petSpeed * beat * this.way;
    }
    this.x = Math.min(this.to, Math.max(this.from, this.x));
    const step = pose === 'run' || pose === 'hop' ? this.step >> 1 : this.step;
    const odd = step % 2;
    const frames = (pose === 'type' && this.sheet.alone[prefs.petTypist]) || this.sheet[pose];
    const frame = pose === 'type' ? frames[idle < TYPE_PAUSE ? 1 + this.strokes % 2 : 0] : frames[step % frames.length];
    const up = pose === 'hop' ? [0, 5, 7, 5][step % 4] : pose === 'run' ? odd : 0;
    const x = Math.round(this.x * devicePixelRatio) / devicePixelRatio; // 停在整像素上，不然会糊
    const { style, dataset } = this.element;
    style.backgroundPositionX = `${-frame * this.sheet.width}px`;
    style.transform = `translate(${x}px, ${-up}px) scaleX(${this.way})`;
    dataset.pose = pose;
    dataset.odd = odd;
    dataset.way = this.way;
    if (pose === 'run') this.home.dataset.odd = (this.step >> 4) % 2; // 星星跟着眨
    const lively = frames.length > 1 && !calm.matches; // 站着的时候会歪歪头，眨眨眼
    const next = { run: beat, hop: PACE, type: (idle < TYPE_PAUSE ? TYPE_PAUSE : TYPE) - idle + 5, stand: !lively ? 20100 - quiet : frame === this.sheet.blink ? 300 : 2400, sleep: 3200 }[pose];
    if (!(calm.matches && pose === 'sleep')) this.timer = setTimeout(() => this.tick(), next);
  }
}

// ---------- 画出来 ----------

const PATTERNS = { bubu: 'faces', night: 'stars', meadow: 'meadow', hearts: 'hearts', tea: 'paws', bamboo: 'bamboo', picnic: 'checks' };

// 底色有多亮，0 到 1
const brightness = (colors) => colors.reduce((sum, color) => sum + [0.299, 0.587, 0.114].reduce((part, k, i) => part + k * parseInt(color.slice(1 + i * 2, 3 + i * 2), 16) / 255, 0), 0) / colors.length;
const inkOn = (...colors) => brightness(colors) > 0.55 ? '#3b2a33' : '#fbf6ff';

// 给一个节点穿上皮肤。自己配的，字用深色还是浅色看底色定，怎么配都看得清
function dressBar(node, bar) {
  Object.assign(node.dataset, { bar, pattern: bar === 'custom' ? prefs.barPattern : PATTERNS[bar] ?? 'none' });
  if (node.dataset.pattern === 'faces') paintFaces();
  node.style.setProperty('--bar-zoom', 1 + prefs.barHeight / 112); // 栏高了，字也大一点
  const { barFrom, barTo, barPill } = prefs;
  const ink = inkOn(barFrom, barTo);
  const mix = (part) => `color-mix(in srgb, ${ink} ${part}%, transparent)`;
  const own = { back: `linear-gradient(90deg, ${barFrom}, ${barTo})`, text: mix(80), strong: ink, pill: barPill, on: inkOn(barPill), hover: mix(14), ink: `color-mix(in srgb, ${barPill} 45%, transparent)` };
  for (const [name, value] of Object.entries(own)) node.style.setProperty(`--bar-${name}`, bar === 'custom' ? value : '');
}

// 皮肤用在整个网站的时候，侧栏底下也有花纹。页面的颜色见 paintPage
const dressPage = () => dressBar(document.querySelector('.wallpaper'), document.documentElement.dataset.wide === 'all' ? prefs.bar : 'plain');

// 中间没有字的那一段，给小动物跑，头像也只铺在这里
function freeSpace(home) {
  const [windows, right] = [home.querySelector('.windows'), home.querySelector('.right')];
  const [from, to] = [windows.offsetLeft + windows.offsetWidth + 4, right.offsetLeft - 6];
  home.style.setProperty('--free-left', `${from}px`);
  home.style.setProperty('--free-right', `${home.clientWidth - to}px`);
  return [from, to];
}

// cells 是它在 tmux 那一行里占第几格到第几格，点它的时候要用
function paintStatus(home, session, { windows, title, time, date, from, to }, cols) {
  const at = (node, ...cells) => Object.assign(node, { cells });
  const key = (index) => index <= 9 && keyFor('window') ? chordLabel(keyFor('window').replace('#', index)) : '';
  const add = el('span', { className: 'add', textContent: '+', title: t`新建一个窗口`, onmousedown: (event) => { event.preventDefault(); event.stopPropagation(); changeWindow('add'); } });
  home.replaceChildren(
    ...(prefs.barSession ? [at(el('b', { className: 'session', textContent: session, title: session }), 0, windows[0].from - 1)] : []),
    el('span', { className: 'windows' }, ...windows.map(({ index, name, current, ringing, zoomed, from, to }) => at(el('span', { className: `window${current ? ' current' : ''}${ringing ? ' ringing' : ''}`, title: [name, key(index)].filter(Boolean).join('  ') },
      el('i', { textContent: index }), el('span', { textContent: name + (zoomed ? ' ⤢' : '') })), from, to)), add),
    at(el('span', { className: 'right' }, ...(title && prefs.barTitle ? [el('span', { textContent: title })] : []), ...(time && prefs.barClock ? [el('b', { textContent: time, title: date })] : [])), to, cols));
}

class StatusBar {
  constructor(view) {
    this.view = view;
    this.element = el('div', { className: 'status-bar', hidden: true });
    this.pet = new Pet(this.element);
    view.element.append(this.element);
    this.reserve('bottom'); // 多半在底下，先留好，省得接上以后再变一次大小
    const { term } = view;
    term.onRender(({ start, end }) => { if (start === 0 || end === term.rows - 1) this.look(); });
    term.onWriteParsed(() => { if (!this.element.hidden && prefs.pet !== 'none') this.pet.beat(); });
    // 点的还是底下那一行：换窗口、右键菜单、滚轮都归 tmux
    for (const type of ['mousedown', 'wheel']) this.element.addEventListener(type, (event) => this.pass(event));
    this.element.oncontextmenu = (event) => event.preventDefault();
  }

  pass(event) {
    if (event.shiftKey) return;
    event.preventDefault();
    const { term, screen } = this.view;
    const { left, top, width, height } = screen.querySelector('.xterm-screen').getBoundingClientRect();
    const tall = height / term.rows;
    let node = event.target;
    while (node !== this.element && !node.cells) node = node.parentNode;
    const [from, to] = node.cells ?? this.free;
    const clientX = left + (from + to) / 2 * width / term.cols; // 栏上的字排得比 tmux 那一行松，换算回去
    const { type, button, buttons, ctrlKey, altKey, metaKey, deltaX, deltaY, deltaMode } = event;
    const init = { bubbles: true, cancelable: true, clientX, clientY: top + (this.row + 0.5) * tall, button, buttons, ctrlKey, altKey, metaKey, deltaX, deltaY, deltaMode };
    term.element.dispatchEvent(new event.constructor(type, init));
    if (type !== 'mousedown') return;
    // 松手也算在同一格。照实际位置发的话会落在别的格子，甚至终端外面，tmux 就乱了
    window.addEventListener('mouseup', (up) => {
      up.stopImmediatePropagation();
      term.element.dispatchEvent(new MouseEvent('mouseup', { ...init, buttons: 0 }));
    }, { capture: true, once: true });
  }

  // 栏比一行高的那一截，从终端里让出来。side 是栏在哪一头，认不出来就不让
  reserve(side) {
    const GAP = 7; // 和终端之间留的缝，style.css 里的 --gap
    const { style } = this.view.element;
    const extra = (end) => `${side === end && prefs.bar !== 'plain' ? Number(prefs.barHeight) + GAP : 0}px`;
    const before = style.getPropertyValue('--bar-top') + style.getPropertyValue('--bar-bottom');
    style.setProperty('--bar-top', extra('top'));
    style.setProperty('--bar-bottom', extra('bottom'));
    if (before && before !== extra('top') + extra('bottom')) this.view.fit();
  }

  // 那一行在最底下，或者最上面
  look(force) {
    const { term, element, screen, session } = this.view;
    const { bar, pet } = prefs;
    const { active } = term.buffer;
    let status = null;
    if (bar !== 'plain' || pet !== 'none') {
      for (this.row of [term.rows - 1, 0]) if ((status = readStatus(active.getLine(active.viewportY + this.row), term.cols))) break;
    }
    if (!status) this.drawn = '';
    this.element.hidden = !status;
    // tmux 在那一行问话的时候也认不出来，高度先留着。一直没认出来过，才是你自己改过样子
    if (!status) return void (this.known || (this.giveUp ??= setTimeout(() => { if (!this.known) this.reserve(null); }, 3000)));
    this.known = true;
    this.reserve(this.row ? 'bottom' : 'top');
    const inner = screen.querySelector('.xterm-screen');
    const now = [status.text, session, bar, pet, this.row, term.cols, term.rows, inner.clientWidth, inner.clientHeight, screen.clientWidth, screen.clientHeight].join('|');
    if (now === this.drawn && !force) return;
    this.drawn = now;
    const [box, cells] = [element.getBoundingClientRect(), inner.getBoundingClientRect()];
    if (!cells.width) return void (this.drawn = '');
    const tall = cells.height / term.rows;
    const top = cells.top - box.top + this.row * tall;
    dressBar(this.element, bar);
    this.element.dataset.side = this.row ? 'bottom' : 'top';
    this.element.style.setProperty('--row', `${this.row ? box.height - top : top + tall}px`);
    this.free = [status.from, status.to];
    paintStatus(this.element, session, status, term.cols);
    this.element.append(this.pet.element);
    this.pet.place(freeSpace(this.element));
  }
}

// 设置里给你看的样子，里面的小动物一直在跑
function statusPreview() {
  const home = el('div', { className: 'status-bar' });
  dressBar(home, prefs.bar);
  home.dataset.side = 'bottom';
  const box = el('div', { className: 'bar-preview' }, home);
  box.style.setProperty('--row', `${33 + Number(prefs.barHeight)}px`);
  requestAnimationFrame(() => {
    if (!home.isConnected) return;
    const windows = [{ index: '0', name: 'claude', current: true }, { index: '1', name: 'bash' }];
    paintStatus(home, 'work', { windows, title: t`改一下状态栏`, time: '15:58', date: '' });
    const pet = new Pet(home);
    pet.busyUntil = Infinity;
    pet.place(freeSpace(home));
  });
  return box;
}
