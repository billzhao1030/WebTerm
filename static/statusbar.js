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

const sheets = new Map(); // 每种只画一次：四张并排，迈一步、再迈一步、站着、睡着
function petSheet(kind) {
  if (!sheets.has(kind)) {
    const { body, legs, sleep, colors } = PETS[kind];
    const { width, height } = PET_SIZE;
    const canvas = el('canvas', { width: width * 4, height });
    const paint = canvas.getContext('2d');
    [...legs.map((pair) => [...body, ...pair]), sleep].forEach((rows, frame) => rows.forEach((row, y) => [...row].forEach((dot, x) => {
      if (dot === '.') return;
      paint.fillStyle = colors[dot];
      paint.fillRect(frame * width + x, y, 1, 1);
    })));
    sheets.set(kind, `url(${canvas.toDataURL()})`);
  }
  return sheets.get(kind);
}

const petFace = (kind) => {
  const face = el('span', { className: 'pet-face' });
  face.style.backgroundImage = petSheet(kind);
  return face;
};

const calm = matchMedia('(prefers-reduced-motion: reduce)'); // 系统里关了动画的，就只站着和睡
const pets = new Set();
document.addEventListener('visibilitychange', () => { if (!document.hidden) pets.forEach((pet) => pet.wake()); });

class Pet {
  constructor(home) {
    this.home = home;
    this.element = el('div', { className: 'pet', title: t`摸一下` });
    this.element.onmousedown = (event) => { event.preventDefault(); event.stopPropagation(); this.hop(); };
    this.beats = [];
    this.busyUntil = this.hopUntil = -Infinity;
    [this.x, this.way, this.step] = [0, 1, 0];
    pets.add(this);
  }

  // 能走动的那一段，从 from 到 to 像素。放不下就不出来
  place(kind, from, to) {
    const { width, height, scale } = PET_SIZE;
    [this.from, this.to] = [from + 4, to - width * scale - 4];
    this.element.hidden = kind === 'none' || this.to < this.from;
    if (this.element.hidden) return;
    Object.assign(this.element.style, { width: `${width * scale}px`, height: `${height * scale}px`, backgroundImage: petSheet(kind), backgroundSize: `${width * scale * 4}px` });
    if (!this.element.parentNode) this.home.append(this.element);
    this.wake();
  }

  // 终端有了新输出。两秒多里连着来四次才算在忙，状态栏上的钟走一下不算
  beat() {
    const now = performance.now();
    this.beats.push(now);
    if (this.beats.length > 4) this.beats.shift();
    if (this.beats.length < 4 || now - this.beats[0] > 2500) return;
    if (now > this.busyUntil) this.since = now;
    this.busyUntil = now + 1500;
    this.wake();
  }

  hop() {
    this.hopUntil = performance.now() + 1300;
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
    const { width, scale } = PET_SIZE;
    if (this.since && now > this.busyUntil) { // 忙了十秒以上，忙完了高兴一下
      if (this.busyUntil - this.since > 10000) this.hopUntil = now + 1300;
      this.since = 0;
    }
    const quiet = now - Math.max(this.busyUntil, this.hopUntil);
    const pose = quiet > 20000 ? 'sleep' : quiet > 0 || calm.matches ? 'stand' : now < this.hopUntil ? 'hop' : 'run';
    this.step++;
    if (pose === 'run') {
      if (this.x >= this.to) this.way = -1;
      if (this.x <= this.from) this.way = 1;
      this.x += 4 * this.way;
    }
    this.x = Math.min(this.to, Math.max(this.from, this.x));
    const odd = this.step % 2;
    const frame = { sleep: 3, stand: 2 }[pose] ?? odd;
    const up = pose === 'hop' ? [0, 5, 7, 5][this.step % 4] : pose === 'run' ? odd : 0;
    const { style, dataset } = this.element;
    style.backgroundPositionX = `${-frame * width * scale}px`;
    style.transform = `translate(${this.x}px, ${-up}px) scaleX(${this.way})`;
    dataset.pose = pose;
    dataset.odd = odd;
    if (pose === 'run') this.home.dataset.odd = (this.step >> 3) % 2; // 星星跟着眨
    const next = { run: 110, hop: 110, stand: 20100 - quiet, sleep: 1600 }[pose];
    if (!(calm.matches && pose === 'sleep')) this.timer = setTimeout(() => this.tick(), next);
  }
}

// ---------- 画出来 ----------

// wide 是一格多宽，shift 是第一格离左边多远
function paintStatus(home, session, status, wide, shift) {
  const at = (node, from, to) => {
    node.style.left = `${shift + from * wide}px`;
    if (to) node.style.width = `${(to - from) * wide}px`;
    return node;
  };
  // 终端里一格的宽窄是凑整过的，字照着缩，不然窗口名会被切掉一点
  home.style.setProperty('--bar-size', `${prefs.size * Math.min(1, wide / (widthOf('0', fontFamily()) / 100 * prefs.size))}px`);
  const { windows, title, time, date } = status;
  const first = windows[0].from;
  home.replaceChildren(
    at(el('b', { className: 'session', textContent: session, title: session }), 0, first - 1),
    ...windows.map(({ index, name, current, ringing, zoomed, from, to }) => at(el('span', { className: `window${current ? ' current' : ''}${ringing ? ' ringing' : ''}` },
      el('i', { textContent: index }), el('span', { textContent: name + (zoomed ? ' ⤢' : '') })), from, Math.max(to, from + 3))),
    el('span', { className: 'right' }, el('span', { textContent: title ?? '' }), ...(time ? [el('b', { textContent: time, title: date })] : [])));
}

class StatusBar {
  constructor(view) {
    this.view = view;
    this.element = el('div', { className: 'status-bar', hidden: true });
    this.pet = new Pet(this.element);
    view.element.append(this.element);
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
    const { top, height } = this.view.screen.querySelector('.xterm-screen').getBoundingClientRect();
    const tall = height / this.view.term.rows;
    const { type, clientX, button, buttons, ctrlKey, altKey, metaKey, deltaX, deltaY, deltaMode } = event;
    const init = { bubbles: true, cancelable: true, clientX, clientY: top + (this.row + 0.5) * tall, button, buttons, ctrlKey, altKey, metaKey, deltaX, deltaY, deltaMode };
    this.view.term.element.dispatchEvent(new event.constructor(type, init));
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
    if (!status) return;
    const inner = screen.querySelector('.xterm-screen');
    const now = [status.text, session, bar, pet, this.row, term.cols, term.rows, inner.clientWidth, inner.clientHeight, screen.clientWidth, screen.clientHeight].join('|');
    if (now === this.drawn && !force) return;
    this.drawn = now;
    const [box, cells] = [element.getBoundingClientRect(), inner.getBoundingClientRect()];
    if (!cells.width) return void (this.drawn = '');
    const [wide, tall] = [cells.width / term.cols, cells.height / term.rows];
    const top = cells.top - box.top + this.row * tall;
    Object.assign(this.element.dataset, { bar, side: this.row ? 'bottom' : 'top' });
    this.element.style.setProperty('--row', `${this.row ? box.height - top : top + tall}px`);
    const shift = cells.left - this.element.getBoundingClientRect().left;
    if (bar === 'plain') this.element.replaceChildren();
    else paintStatus(this.element, session, status, wide, shift);
    this.element.append(this.pet.element);
    this.pet.place(pet, shift + status.from * wide, shift + status.to * wide);
  }
}

// 设置里给你看的样子，里面的小动物一直在跑
function statusPreview() {
  const home = el('div', { className: 'status-bar' });
  Object.assign(home.dataset, { bar: prefs.bar, side: 'bottom', preview: '' });
  const box = el('div', { className: 'bar-preview' }, home);
  requestAnimationFrame(() => {
    if (!home.isConnected) return;
    const [wide, cols] = [8, Math.floor((home.clientWidth - 24) / 8)];
    const windows = [{ index: '0', name: 'claude', current: true, from: 7, to: 16 }, { index: '1', name: 'bash', from: 17, to: 24 }];
    paintStatus(home, 'work', { windows, title: t`改一下状态栏`, time: '15:58', date: '' }, wide, 12);
    const pet = new Pet(home);
    pet.busyUntil = Infinity;
    pet.place(prefs.pet, 12 + 25 * wide, 12 + (cols - 24) * wide);
  });
  return box;
}
