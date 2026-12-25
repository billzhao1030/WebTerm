'use strict';

// 系统监控。它是分屏里的一个面板，和终端一样能拖、能并排；侧栏底下那条小数字点了就打开它。数据来自 sysmon/。

const MONITOR = 'monitor:'; // 会话名里不会有冒号，不会和终端重名
const percent = (value) => `${value && value < 10 ? value.toFixed(1) : Math.round(value)}%`;
const megabytes = (mb) => readable(mb * 1048576);
const perSecond = (bytes) => `${readable(Math.round(bytes))}/s`;
const svg = (name, attributes = {}) => {
  const node = document.createElementNS('http://www.w3.org/2000/svg', name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  return node;
};

function uptime(seconds) {
  const [days, hours, minutes] = [Math.floor(seconds / 86400), Math.floor(seconds / 3600) % 24, Math.floor(seconds / 60) % 60];
  return days ? t`${days} 天 ${hours} 小时` : t`${hours} 小时 ${minutes} 分钟`;
}

// 纵轴顶上的整数：1、2、5、10… 再乘上 KB、MB
function roundUp(value) {
  const unit = 1024 ** Math.max(1, Math.floor(Math.log(Math.max(value, 1)) / Math.log(1024)));
  return unit * ([1, 2, 5, 10, 20, 50, 100, 200, 500].find((n) => n * unit >= value) ?? 1024);
}

// 最近十分钟的曲线。横轴按时间，不按第几个点：没人看的时候记得稀。lines：[[名字, 怎么从一个点里取数], ...]
class Chart {
  constructor(lines, { top = () => 100, show = percent } = {}) {
    Object.assign(this, { lines, top, show, points: [] });
    this.paths = lines.map((_, i) => [svg('path', { class: `area s${i + 1}` }), svg('path', { class: `line s${i + 1}` })]);
    const plot = svg('svg', { viewBox: '0 0 1000 100', preserveAspectRatio: 'none' });
    plot.append(...this.paths.flat());
    this.limit = el('span', { className: 'limit' });
    this.cross = el('i', { className: 'cross', hidden: true });
    this.tip = el('div', { className: 'tip', hidden: true });
    this.plot = el('div', { className: 'plot' }, plot, this.limit, this.cross, this.tip);
    this.plot.onpointermove = this.plot.onpointerdown = ({ clientX }) => { this.pointer = clientX; this.point(); };
    this.plot.onpointerleave = () => { this.pointer = null; this.point(); };
    this.element = el('div', { className: 'chart' }, this.plot, el('div', { className: 'axis' }, el('span', { textContent: t`10 分钟前` }), el('span', { textContent: t`现在` })));
  }

  x(point) { return 1 - (this.points.at(-1).ts - point.ts) / this.window; }

  draw(points, window) {
    this.points = points.filter(({ ts }) => ts >= points.at(-1).ts - window);
    this.window = window;
    const top = this.top(Math.max(...this.points.flatMap((point) => this.lines.map(([, value]) => value(point) ?? 0))));
    this.limit.textContent = this.show(top);
    this.lines.forEach(([, value], i) => {
      const spots = this.points.map((point) => [(this.x(point) * 1000).toFixed(1), (100 - Math.min(1, (value(point) ?? 0) / top) * 98).toFixed(1)].join(' '));
      const [area, line] = this.paths[i];
      line.setAttribute('d', `M${spots.join('L')}`);
      area.setAttribute('d', `M${spots.join('L')}L1000 100L${spots[0].split(' ')[0]} 100Z`);
    });
    this.point();
  }

  // 指着哪一刻，就把那一刻的数都列出来
  point() {
    this.cross.hidden = this.tip.hidden = this.pointer == null || !this.points.length;
    if (this.tip.hidden) return;
    const { left, width } = this.plot.getBoundingClientRect();
    const at = (this.pointer - left) / width;
    const near = this.points.reduce((best, point) => (Math.abs(this.x(point) - at) < Math.abs(this.x(best) - at) ? point : best));
    const x = this.x(near) * width;
    this.cross.style.left = `${x}px`;
    this.tip.replaceChildren(...this.lines.map(([name, value], i) => el('div', {}, ...(this.lines.length > 1 ? [el('i', { className: `key s${i + 1}` })] : []), el('b', { textContent: this.show(value(near) ?? 0) }), name)),
      el('small', { textContent: new Date(near.ts * 1000).toLocaleTimeString(LANG === 'zh' ? 'zh-CN' : 'en-GB') }));
    this.tip.style.left = `${Math.min(Math.max(0, x - this.tip.offsetWidth / 2), width - this.tip.offsetWidth)}px`;
  }
}

class MonitorView {
  constructor() {
    this.name = MONITOR;
    this.label = this.tabTitle = t`系统监控`;
    this.points = [];
    this.stats = new Map(); // 每一格：CPU、内存、每张显卡两格
    this.sortBy = 'cpu';
    this.element = el('div', { className: 'monitor', tabIndex: -1 });
    this.build();
  }

  init({ api: panelApi }) {
    this.panel = panelApi;
    this.timer = setInterval(() => this.load(), 1000);
    this.load();
  }

  build() {
    const card = (title, side, ...body) => el('section', {}, el('h4', {}, el('span', { textContent: title }), side), ...body);
    this.host = el('h3');
    this.about = el('p');
    this.live = el('span', { className: 'live' });
    this.grid = el('div', { className: 'stats' });
    this.cores = el('div', { className: 'cores' });
    this.load15 = el('small');
    this.memory = el('dl');
    this.net = el('div', { className: 'legend' });
    this.disks = el('div', { className: 'disks' });
    this.traffic = new Chart([[t`下行`, ({ down }) => down], [t`上行`, ({ up }) => up]], { top: roundUp, show: perSecond });
    this.sorts = el('div', { className: 'choices' }, ...[['cpu', t`按 CPU`], ['mb', t`按内存`]].map(([key, label]) => {
      const button = el('button', { textContent: label, onclick: () => { this.sortBy = key; this.showProcesses(true); } });
      button.dataset.sort = key;
      return button;
    }));
    this.processes = el('table');
    this.onGpu = el('table');
    this.gpuCard = card(t`占着显存的进程`, '', this.onGpu);
    this.element.append(el('header', {}, el('div', {}, this.host, this.about), this.live), this.grid,
      el('div', { className: 'pair' }, card(t`每个核心`, this.load15, this.cores, this.memory), card(t`网络`, this.net, this.traffic.element)),
      card(t`进程`, this.sorts, this.processes), this.gpuCard, card(t`磁盘`, '', this.disks));
  }

  // 看得见才要数据，服务端也就采得勤一点
  async load() {
    if (this.loading || document.hidden || !this.panel.isVisible) return;
    this.loading = true;
    try {
      const next = await api('GET', `/api/monitor?since=${this.points.at(-1)?.ts ?? 0}`);
      this.failed = 0;
      this.points = [...this.points, ...next.history].filter(({ ts }) => ts > next.ts - next.window - 30);
      this.show(next);
    } catch {
      this.failed = (this.failed ?? 0) + 1;
    } finally {
      this.loading = false;
    }
    const lost = this.failed > 2;
    this.live.classList.toggle('lost', lost);
    this.live.textContent = lost ? t`连不上，正在重试` : t`每秒刷新`;
  }

  stat(key, title, lines, big, about) {
    if (!this.stats.has(key)) {
      const made = { big: el('strong'), about: el('p'), side: el('small'), chart: new Chart(lines) };
      made.element = el('section', {}, el('h4', {}, el('span', { textContent: title }), made.side), made.big, made.about, made.chart.element);
      made.element.dataset.stat = key;
      this.stats.set(key, made);
      this.grid.append(made.element);
    }
    const stat = this.stats.get(key);
    stat.big.textContent = percent(big);
    stat.about.textContent = about;
    stat.chart.draw(this.points, this.now.window);
    return stat;
  }

  show(now) {
    this.now = now;
    const { memory, gpus } = now;
    const last = this.points.at(-1);
    this.host.textContent = now.host;
    this.about.textContent = [now.cpu, t`开机 ${uptime(now.uptime)}`].filter(Boolean).join(' · ');
    const load = now.load.map((n) => n.toFixed(1)).join(' / ');
    this.stat('cpu', 'CPU', [['CPU', ({ cpu }) => cpu]], last.cpu, t`${now.cores.length} 线程`);
    this.stat('mem', t`内存`, [[t`内存`, ({ mem }) => mem]], last.mem, `${megabytes(memory.used)} / ${megabytes(memory.total)}`);
    gpus.forEach((gpu, i) => {
      const nth = gpus.length > 1 ? `GPU ${gpu.index}` : 'GPU';
      const about = [gpu.temp != null && `${gpu.temp} °C`, gpu.power != null && `${Math.round(gpu.power)}${gpu.limit ? ` / ${Math.round(gpu.limit)}` : ''} W`, gpu.fan != null && t`风扇 ${gpu.fan}%`].filter(Boolean).join(' · ');
      this.stat(`gpu${i}`, nth, [[nth, (point) => point.gpus[i]?.[0]]], gpu.util, about).side.textContent = gpu.name.replace('NVIDIA ', '');
      this.stat(`vram${i}`, gpus.length > 1 ? t`显存 ${gpu.index}` : t`显存`, [[t`显存`, (point) => point.gpus[i]?.[1]]], gpu.mem, `${megabytes(gpu.used)} / ${megabytes(gpu.total)}`);
    });

    this.load15.textContent = t`1、5、15 分钟负载 ${load}`;
    this.cores.style.setProperty('--columns', Math.min(16, now.cores.length));
    while (this.cores.children.length < now.cores.length) this.cores.append(el('div', {}, el('i')));
    now.cores.forEach((value, i) => {
      const core = this.cores.children[i];
      core.title = t`核心 ${i}：${percent(value)}`;
      core.firstChild.style.height = `${value}%`;
    });
    this.memory.replaceChildren(...[[t`内存已用`, megabytes(memory.used)], [t`文件缓存`, megabytes(memory.cached)], [t`交换区`, `${megabytes(memory.swap_used)} / ${megabytes(memory.swap_total)}`]]
      .map(([name, value]) => el('div', {}, el('dt', { textContent: name }), el('dd', { textContent: value }))));

    this.net.replaceChildren(...[[t`下行`, last.down], [t`上行`, last.up]].map(([name, value], i) => el('span', {}, el('i', { className: `key s${i + 1}` }), name, el('b', { textContent: perSecond(value) }))));
    this.traffic.draw(this.points, now.window);
    this.disks.replaceChildren(...now.disks.map(({ path, used, free, pct }) => {
      const bar = el('i');
      bar.style.width = `${pct}%`;
      return el('div', { className: pct >= 90 ? 'full' : '' }, el('b', { textContent: path }),
        el('span', { textContent: t`用了 ${megabytes(used * 1024)}（${percent(pct)}），剩 ${megabytes(free * 1024)}` }), el('div', { className: 'meter' }, bar));
    }));
    this.showProcesses();
  }

  showProcesses(force) {
    if (!this.now) return;
    for (const button of this.sorts.children) button.setAttribute('aria-pressed', button.dataset.sort === this.sortBy);
    const { top, gpu_processes: onGpu } = this.now;
    const next = JSON.stringify([top, onGpu]);
    const picked = getSelection();
    if (!force && (next === this.shown || (!picked.isCollapsed && this.element.contains(picked.anchorNode)))) return; // 正选着字要复制，先别换掉
    this.shown = next;
    const table = (node, columns, rows) => node.replaceChildren(
      el('thead', {}, el('tr', {}, ...columns.map(([title, , className = '', about = '']) => el('th', { textContent: title, className, title: about })))),
      el('tbody', {}, ...rows.map((row) => el('tr', {}, ...columns.map(([, value, className = '']) => el('td', { className }, ...[value(row)].flat()))))));
    const who = [t`进程`, ({ label, command }) => [el('b', { textContent: label, title: command }), el('span', { textContent: command, title: command })], 'what'];
    const rest = [[t`用户`, ({ user }) => user, 'extra'], ['PID', ({ pid }) => String(pid), 'number']];
    table(this.processes, [who, ['CPU', ({ cpu }) => `${Math.round(cpu)}%`, 'number', t`100% 是占满一个核心`], [t`内存`, ({ mb }) => megabytes(mb), 'number'], ...rest],
      [...top].sort((a, b) => b[this.sortBy] - a[this.sortBy]).slice(0, 12));
    this.gpuCard.hidden = !onGpu.length;
    table(this.onGpu, [who, [t`显存`, ({ mb }) => megabytes(mb), 'number'], [t`用来`, ({ kind }) => ({ C: t`计算`, G: t`画图` })[kind] ?? kind, 'extra'], ...rest], onGpu);
  }

  focus() { requestAnimationFrame(() => { if (this.panel.isActive && !typingElsewhere()) this.element.focus({ preventScroll: true }); }); }
  nudge() { this.load(); }
  restyle() {}
  dispose() { clearInterval(this.timer); }
}

function openMonitor() {
  const open = panelOf(MONITOR);
  if (open) open.api.setActive();
  else dock.addPanel({ id: 'monitor', component: 'monitor', title: t`系统监控` });
  focusActive();
}

// ---------- 侧栏底下的小数字 ----------

const gauge = $('#gauge');
gauge.title = t`系统监控`;
gauge.onclick = () => { setDrawer(false); openMonitor(); };

let turn = 0;
async function showGauge() {
  const alerts = prefs.notify && (prefs.fullAlert || prefs.gpuAlert);
  const { hidden } = document;
  if (hidden && (!alerts || ++turn % 4)) return; // 没在看：一分钟问一次就够，只为了提醒
  const wanted = prefs.sideLoad && !hidden;
  const latest = wanted || alerts ? await api('GET', wanted ? '/api/load' : '/api/load?idle').catch(() => null) : null; // 断线时终端自己会说
  if (latest) checkLoad(latest);
  if (hidden) return;
  const load = wanted ? latest : null;
  const cells = load ? [['CPU', load.cpu], [t`内存`, load.mem], ['GPU', load.gpu], [t`显存`, load.vram]].filter(([, value]) => value != null) : [];
  gauge.replaceChildren(icon('pulse'), ...(cells.length ? cells.map(([name, value]) => {
    const cell = el('span', { className: 'cell' }, el('small', { textContent: name }), `${Math.round(value)}%`);
    cell.classList.toggle('high', value >= 90);
    return cell;
  }) : [el('span', { textContent: t`系统监控` })]));
  gauge.classList.toggle('numbers', cells.length > 0);
}
setInterval(showGauge, 15000); // 每要一次服务器就得采一次，别太勤
document.addEventListener('visibilitychange', showGauge);
showGauge();
