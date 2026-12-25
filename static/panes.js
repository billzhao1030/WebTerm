'use strict';

// 你自己 tmux 里的左右、上下分格：分隔线只有一个字符宽，很难按准。这里把能抓的范围加宽，鼠标移上去会变样子。
// 真正挪线的还是 tmux：替你把鼠标按在线上，再把移动告诉它。所以 tmux 的鼠标模式要开着。
// 平时什么都不做，鼠标动了才算一下。

const GRAB = { x: 6, y: 3 }; // 线两边各多出几个像素
const LINES = { x: /[│┃║|├┤┣┫╠╣]/, y: /[─━═┬┴┳┻╦╩-]/ };

// tmux 的布局：`119x51,0,0{59x51,0,0,1,59x51,60,0,2}`，花括号是左右，方括号是上下。
// 返回每条分隔线：{ axis: 'x' 左右拖, at: 第几列, from, to: 从第几行到第几行 }，axis 是 'y' 就行列对调
function dividersOf(layout = '') {
  const found = [];
  let rest = layout.replace(/^[0-9a-f]{4},/, '');
  const cell = () => {
    const size = rest.match(/^(\d+)x(\d+),(\d+),(\d+)(,\d+)?/);
    if (!size) throw new Error('layout');
    rest = rest.slice(size[0].length);
    const [width, height, x, y] = size.slice(1, 5).map(Number);
    const close = { '{': '}', '[': ']' }[rest[0]];
    if (close) {
      const inside = [];
      do {
        rest = rest.slice(1);
        inside.push(cell());
      } while (rest[0] === ',');
      if (rest[0] !== close) throw new Error('layout');
      rest = rest.slice(1);
      for (const one of inside.slice(0, -1)) {
        found.push(close === '}' ? { axis: 'x', at: one.x + one.width, from: y, to: y + height - 1 } : { axis: 'y', at: one.y + one.height, from: x, to: x + width - 1 });
      }
    }
    return { x, y, width, height };
  };
  try {
    cell();
  } catch {
    return []; // 认不出的布局就当没有，照原来的样子用
  }
  return found;
}

class PaneGrip {
  constructor(view) {
    this.view = view;
    this.asked = 0;
    this.line = el('div', { className: 'pane-line', hidden: true });
    view.element.append(this.line);
    const { screen } = view;
    screen.addEventListener('mousemove', (event) => { if (!this.held && !event.buttons) this.show(this.find(event)); });
    screen.addEventListener('mouseleave', () => { if (!this.held) this.show(null); });
    screen.addEventListener('mousedown', (event) => this.grab(event), true); // 赶在 xterm 前面
  }

  // 鼠标在第几格。小数，方便算离线有多远
  cellAt({ clientX, clientY }) {
    const { left, top, width, height } = this.view.screen.querySelector('.xterm-screen').getBoundingClientRect();
    const { cols, rows } = this.view.term;
    return { x: (clientX - left) / width * cols, y: (clientY - top) / height * rows, wide: width / cols, tall: height / rows, left, top };
  }

  glyph(column, row) {
    const { active } = this.view.term.buffer;
    return active.getLine(active.viewportY + row)?.getCell(column)?.getChars() ?? '';
  }

  find(event) {
    const { term, state } = this.view;
    if (state !== 'open' || term.modes.mouseTrackingMode === 'none' || event.shiftKey || event.altKey) return null; // 按住 Shift 或 Option 是要选字
    const mouse = this.cellAt(event);
    const layout = sessions.find(({ name }) => name === this.view.name)?.layout;
    if (layout !== this.layout) {
      this.layout = layout;
      this.dividers = dividersOf(layout);
    }
    let best = null;
    for (const divider of this.dividers ?? []) {
      const { axis } = divider;
      const [across, along, size] = axis === 'x' ? [mouse.x, mouse.y, mouse.wide] : [mouse.y, mouse.x, mouse.tall];
      const status = this.statusLines(divider);
      const at = divider.at + (axis === 'y' ? status : 0);
      const [from, to] = [divider.from, divider.to].map((n) => n + (axis === 'x' ? status : 0));
      const off = Math.abs(across - at - 0.5) - 0.5; // 离这一格的边有几格
      if (status < 0 || off * size > GRAB[axis] || along < from || along >= to + 1 || (best && best.off <= off)) continue;
      best = { axis, at, from, to, off };
    }
    if (!best && performance.now() - this.asked > 2000 && this.onLine(mouse)) { // 像是刚分出来的格子，问一下
      this.asked = performance.now();
      refreshSessions({ quiet: true });
    }
    return best;
  }

  // 状态栏在上面的话，画面整个往下挪几行。对着画面找；怎么都对不上，说明布局已经变了，返回 -1
  statusLines({ axis, at, from, to }) {
    const spots = [0.15, 0.4, 0.6, 0.85].map((part) => Math.round(from + (to - from) * part));
    return [0, 1, 2, 3, 4, 5].find((down) => spots.filter((n) => LINES[axis].test(axis === 'x' ? this.glyph(at, n + down) : this.glyph(n, at + down))).length > 2) ?? -1;
  }

  onLine({ x, y }) {
    const [column, row] = [Math.floor(x), Math.floor(y)];
    return [-1, 0, 1].every((n) => LINES.x.test(this.glyph(column, row + n))) || [-1, 0, 1].every((n) => LINES.y.test(this.glyph(column + n, row)));
  }

  show(divider) {
    const { element } = this.view;
    this.line.hidden = !divider;
    if (!divider) return void delete element.dataset.grip;
    element.dataset.grip = divider.axis;
    const { wide, tall, left, top } = this.cellAt({ clientX: 0, clientY: 0 });
    const home = element.getBoundingClientRect();
    const [x, y] = [left - home.left, top - home.top];
    const { axis, at, from, to } = divider;
    const box = axis === 'x' ? [x + (at + 0.5) * wide - 1.5, y + from * tall, 3, (to - from + 1) * tall] : [x + from * wide, y + (at + 0.5) * tall - 1.5, (to - from + 1) * wide, 3];
    ['left', 'top', 'width', 'height'].forEach((side, i) => { this.line.style[side] = `${box[i]}px`; });
  }

  grab(event) {
    if (event.button || event.ctrlKey || this.held) return;
    const divider = this.find(event);
    if (!divider) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    this.view.term.focus();
    const { axis, from, to } = divider;
    const key = axis === 'x' ? 'x' : 'y';
    const along = Math.min(to, Math.max(from, Math.floor(axis === 'x' ? this.cellAt(event).y : this.cellAt(event).x)));
    const start = this.cellAt(event)[key] - divider.at; // 按在线旁边几个像素，也不会一按就跳
    const { cols, rows } = this.view.term;
    const last = (axis === 'x' ? cols : rows) - 1;
    let at = divider.at;
    const tell = (button, end = 'M') => this.view.send(`\x1b[<${button};${(axis === 'x' ? at : along) + 1};${(axis === 'x' ? along : at) + 1}${end}`);
    const move = (next) => {
      if (!next.buttons) return drop(); // 在窗口外面松的手
      const wanted = Math.min(last, Math.max(0, Math.round(this.cellAt(next)[key] - start)));
      if (wanted === at) return;
      at = wanted;
      tell(32);
      this.show({ ...divider, at });
    };
    const drop = () => {
      removeEventListener('mousemove', move, true);
      removeEventListener('mouseup', drop, true);
      removeEventListener('blur', drop);
      this.held = false;
      tell(0, 'm');
      this.show(null);
      setTimeout(refreshSessions, 150, { quiet: true }); // 等 tmux 挪完
    };
    this.held = true;
    addEventListener('mousemove', move, true);
    addEventListener('mouseup', drop, true);
    addEventListener('blur', drop);
    tell(0);
    this.show(divider);
  }
}
