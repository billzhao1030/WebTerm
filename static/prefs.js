'use strict';

// 所有设置都在这里：有哪些、默认是什么、怎么变成页面的样子。设置窗口（settings.js）照着 SETTINGS 画，加一项只要加一行。
// 在 <head> 里就执行，打开页面时不会先闪一下别的样子。每台设备各存各的（localStorage）。

const THEMES = {
  light: {
    label: t`浅色`, page: 'light', dock: 'themeLight', contrast: 4.5,
    colors: {
      background: '#ffffff', foreground: '#24292f', cursor: '#24292f', cursorAccent: '#ffffff', selectionBackground: '#b6d7ff',
      black: '#24292f', red: '#cf222e', green: '#1a7f37', yellow: '#9a6700', blue: '#0969da', magenta: '#8250df', cyan: '#1b7c83', white: '#6e7781',
      brightBlack: '#57606a', brightRed: '#a40e26', brightGreen: '#2da44e', brightYellow: '#bf8700', brightBlue: '#218bff', brightMagenta: '#a475f9', brightCyan: '#3192aa', brightWhite: '#8c959f',
    },
  },
  paper: {
    label: t`米色`, page: 'light', dock: 'themeLight', contrast: 4.5,
    colors: {
      background: '#fbf6e9', foreground: '#433f38', cursor: '#433f38', cursorAccent: '#fbf6e9', selectionBackground: '#e6d9b4',
      black: '#433f38', red: '#c0392b', green: '#5f7a00', yellow: '#9a6a00', blue: '#1f6fb2', magenta: '#a8327a', cyan: '#1f8078', white: '#7a7466',
      brightBlack: '#7a7466', brightRed: '#cb4b16', brightGreen: '#728c00', brightYellow: '#b58900', brightBlue: '#268bd2', brightMagenta: '#6c71c4', brightCyan: '#2aa198', brightWhite: '#93896f',
    },
  },
  dark: {
    label: t`深色`, page: 'dark', dock: 'themeDark', contrast: 1,
    colors: {
      background: '#1e1f24', foreground: '#dcdfe4', cursor: '#dcdfe4', cursorAccent: '#1e1f24', selectionBackground: '#3e4c66',
      black: '#5c6370', red: '#e06c75', green: '#98c379', yellow: '#e5c07b', blue: '#61afef', magenta: '#c678dd', cyan: '#56b6c2', white: '#c8ccd4',
      brightBlack: '#7f8694', brightRed: '#f28b93', brightGreen: '#b3da97', brightYellow: '#f2d49b', brightBlue: '#86c5f7', brightMagenta: '#d79be8', brightCyan: '#7fd0da', brightWhite: '#ffffff',
    },
  },
  night: {
    label: t`夜蓝`, page: 'dark', dock: 'themeDark', contrast: 3,
    colors: {
      background: '#1a1b2e', foreground: '#c8d0f0', cursor: '#c8d0f0', cursorAccent: '#1a1b2e', selectionBackground: '#36406b',
      black: '#4c5378', red: '#f7768e', green: '#9ece6a', yellow: '#e0af68', blue: '#7aa2f7', magenta: '#bb9af7', cyan: '#7dcfff', white: '#c0caf5',
      brightBlack: '#7780a8', brightRed: '#ff9aac', brightGreen: '#b9e08a', brightYellow: '#f0c88a', brightBlue: '#9dbcff', brightMagenta: '#d0b5ff', brightCyan: '#a5deff', brightWhite: '#ffffff',
    },
  },
  mint: {
    label: t`薄荷`, page: 'light', dock: 'themeLight', contrast: 4.5,
    colors: {
      background: '#f8fcf9', foreground: '#22352c', cursor: '#22352c', cursorAccent: '#f8fcf9', selectionBackground: '#bfe3cf',
      black: '#22352c', red: '#b93a3a', green: '#1c7c43', yellow: '#8a6400', blue: '#1b67a8', magenta: '#7f4aa5', cyan: '#0f7377', white: '#61756a',
      brightBlack: '#5c7065', brightRed: '#cf4a4a', brightGreen: '#22904f', brightYellow: '#9a7208', brightBlue: '#2a78bd', brightMagenta: '#935cb9', brightCyan: '#178489', brightWhite: '#7f9388',
    },
  },
};

// ---------- 字体 ----------

// css 是随网页一起发的字体，load 是用之前要先下载好的。苹果和微软的字体不许随网页发，只能用设备上装了的
const LATIN = {
  sf: { label: 'SF Mono', family: '"SF Mono Terminal", "SF Mono", ui-monospace, "JetBrains Mono"', css: 'latin.css', load: 'JetBrains Mono', needs: ['SF Mono Terminal', 'SF Mono', 'ui-monospace'], instead: 'JetBrains Mono' },
  jetbrains: { label: 'JetBrains Mono', family: '"JetBrains Mono"', css: 'latin.css', load: 'JetBrains Mono' },
  fira: { label: 'Fira Code', family: '"Fira Code"', css: 'latin.css', load: 'Fira Code' },
  maple: { label: 'Maple Mono', family: '"WebTerm Maple"', css: 'maple-latin.css', load: 'WebTerm Maple' },
  menlo: { label: 'Menlo / Consolas', family: '' }, // fontFamily 里每次都会垫上它们
  custom: { label: t`自己填…` },
};
const CJK = {
  kai: { label: t`楷体`, family: '"WebTerm Kai", "Kaiti SC", KaiTi', css: 'kai.css', load: 'WebTerm Kai' },
  hei: { label: t`黑体（苹方）`, family: '"PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC"' },
  song: { label: t`宋体`, family: '"Songti SC", SimSun, "Noto Serif CJK SC"' },
  maple: { label: t`Maple 圆体`, family: '"Maple Mono CN"', css: 'maple-mono-cn.css', load: 'Maple Mono CN' },
  custom: { label: t`自己填…` },
};

// ---------- 快捷键 ----------

const isMac = /Mac|iPhone|iPad/.test(navigator.platform);

const narrow = matchMedia('(max-width: 700px)'); // 手机，见 phone.js；宽度和 style.css 里的一致

const desktop = window.webtermApp; // 在桌面 App 里才有，见 app/preload.js

// 写法：修饰键按 Ctrl Alt Shift Meta 的顺序，再加物理按键（event.code）。Digit# 代表 1–9
const KEYS = {
  new: { label: t`新建终端`, key: 'Alt+KeyN' },
  right: { label: t`在右边新建`, key: 'Alt+Backslash' },
  below: { label: t`在下面新建`, key: 'Alt+Shift+Backslash' },
  close: { label: t`关闭当前终端`, key: 'Alt+KeyW' },
  rename: { label: t`给当前终端改名`, key: 'F2' },
  go: { label: t`切到第 1–9 个`, key: 'Alt+Digit#' },
  next: { label: t`下一个终端`, key: 'Alt+BracketRight' },
  previous: { label: t`上一个终端`, key: 'Alt+BracketLeft' },
  columns: { label: t`左右并排`, key: '' },
  rows: { label: t`上下并排`, key: '' },
  grid: { label: t`铺成网格`, key: 'Alt+KeyG' },
  tabs: { label: t`合成一组标签`, key: '' },
  side: { label: t`收起或展开侧栏`, key: 'Alt+KeyS' },
  find: { label: t`搜索输出`, key: 'Ctrl+Shift+KeyF' },
  files: { label: t`打开或关掉文件栏`, key: 'Alt+KeyE' },
  raw: { label: t`卡片和原样显示切换`, key: '' },
  clear: { label: t`清屏`, key: '' },
  bigger: { label: t`字大一点`, key: 'Alt+Equal' },
  smaller: { label: t`字小一点`, key: 'Alt+Minus' },
  settings: { label: t`打开设置`, key: 'Alt+Comma' },
};

// 浏览器占着 ⌘T、⌘W 这些键，App 里没人占，就用 Mac 终端本来的习惯
if (desktop?.platform === 'darwin') {
  const mac = { new: 'Meta+KeyT', right: 'Meta+KeyD', below: 'Shift+Meta+KeyD', close: 'Meta+KeyW', go: 'Meta+Digit#', next: 'Shift+Meta+BracketRight', previous: 'Shift+Meta+BracketLeft',
    clear: 'Meta+KeyK', find: 'Meta+KeyF', files: 'Meta+KeyE', bigger: 'Meta+Equal', smaller: 'Meta+Minus', settings: 'Meta+Comma' };
  for (const [action, key] of Object.entries(mac)) KEYS[action].key = key;
}

function chordOf(event) {
  if (/^(Control|Alt|Shift|Meta|OS)/.test(event.code) || !event.code) return '';
  return [event.ctrlKey && 'Ctrl', event.altKey && 'Alt', event.shiftKey && 'Shift', event.metaKey && 'Meta', event.code].filter(Boolean).join('+');
}

const KEY_NAMES = { Backslash: '\\', BracketRight: ']', BracketLeft: '[', Equal: '=', Minus: '−', Comma: ',', Period: '.', Slash: '/', Semicolon: ';', Quote: "'", Backquote: '`',
  ArrowUp: '↑', ArrowDown: '↓', ArrowLeft: '←', ArrowRight: '→', Space: t`空格`, Escape: 'Esc', Enter: t`回车`, 'Digit#': '1–9' };
function chordLabel(chord) {
  const parts = chord.split('+');
  const key = parts.pop();
  const names = isMac ? { Ctrl: '⌃', Alt: '⌥', Shift: '⇧', Meta: '⌘' } : { Ctrl: 'Ctrl', Alt: 'Alt', Shift: 'Shift', Meta: 'Win' };
  return [...parts.map((part) => names[part]), KEY_NAMES[key] ?? key.replace(/^(Key|Digit)/, '')].join(isMac ? '' : ' + ');
}

// ---------- 设置项 ----------

const WEIGHTS = { 300: t`细`, 400: t`常规`, 500: t`中等`, 600: t`半粗`, 700: t`粗` };
const labels = (table) => Object.fromEntries(Object.entries(table).map(([key, { label }]) => [key, label]));

// type：choice 选一个；range 拖动；toggle 开关；text 填字。when 不成立时不显示
const SETTINGS = {
  look: { title: t`外观`, items: {
    lang: { label: LANG === 'zh' ? '语言 / Language' : t`语言`, type: 'choice', value: 'auto', options: { auto: t`跟随浏览器`, zh: '简体中文', en: 'English' } }, // 见 i18n.js
    theme: { label: t`主题`, type: 'choice', value: 'light', options: { auto: t`跟随系统`, ...labels(THEMES) } },
    accent: { label: t`强调色`, type: 'choice', value: 'theme', options: { theme: t`跟主题`, '#0969da': t`蓝`, '#7c4dff': t`紫`, '#d6336c': t`玫红`, '#d9480f': t`橙`, '#2b8a3e': t`绿` } },
    density: { label: t`疏密`, type: 'choice', value: 'cozy', options: { cozy: t`宽松`, compact: t`紧凑` }, hint: t`卡片之间留多少空` },
    radius: { label: t`圆角`, type: 'range', value: 12, min: 0, max: 20, step: 2, unit: 'px' },
  } },
  font: { title: t`字体`, items: {
    latin: { label: t`英文字体`, type: 'choice', value: 'sf', options: labels(LATIN) },
    latinCustom: { label: t`英文字体名`, type: 'text', value: '', hint: t`填这台设备上装了的字体，比如 Cascadia Code`, when: (p) => p.latin === 'custom' },
    cjk: { label: t`中文字体`, type: 'choice', value: 'kai', options: labels(CJK) },
    cjkCustom: { label: t`中文字体名`, type: 'text', value: '', hint: t`填这台设备上装了的字体，比如 STKaiti`, when: (p) => p.cjk === 'custom' },
    size: { label: t`字号`, type: 'range', value: 13, min: 10, max: 28, step: 1, unit: 'px' },
    weight: { label: t`粗细`, type: 'choice', value: '700', options: WEIGHTS },
    line: { label: t`行距`, type: 'range', value: 1.55, min: 1.2, max: 2.2, step: 0.05, unit: t` 倍` },
    ligatures: { label: t`连字`, type: 'toggle', value: false, hint: t`把 => 和 != 画成一个符号，只在卡片里有` },
  } },
  term: { title: t`终端`, items: {
    start: { label: t`新终端开在`, type: 'choice', value: 'here', options: { here: t`当前终端的目录`, home: t`主目录` } },
    fold: { label: t`输出超过多少行折叠`, type: 'choice', value: '40', options: { 20: '20', 40: '40', 100: '100', 0: t`不折叠` } },
    undo: { label: t`关闭后几秒内可撤销`, type: 'choice', value: '5', options: { 0: t`立刻结束`, 5: t`5 秒`, 15: t`15 秒`, 30: t`30 秒` } },
    notify: { label: t`跑完了提醒我`, type: 'toggle', value: true, hint: t`命令跑了 10 秒以上才结束，或者 Claude Code、Codex 停下来等你的时候。你正看着的不提醒。` },
    dotfiles: { label: t`显示隐藏文件`, type: 'toggle', value: true, hint: t`文件栏里名字以点开头的，比如 .config。文件栏右上角的眼睛也能开关。` },
    cursor: { label: t`光标`, type: 'choice', value: 'block', options: { block: t`方块`, bar: t`竖线`, underline: t`下划线` }, hint: t`用在 Claude Code 这种占满屏幕的程序里，程序自己也可能改它` },
    blink: { label: t`光标闪烁`, type: 'toggle', value: false },
  } },
};

const ITEMS = Object.assign({}, ...Object.values(SETTINGS).map(({ items }) => items));
const DEFAULTS = Object.fromEntries(Object.entries(ITEMS).map(([key, { value }]) => [key, value]));

function valid(key, value) {
  const { type, options, min, max, value: normal } = ITEMS[key];
  if (type === 'choice') return Object.hasOwn(options, value);
  if (type === 'range') return value >= min && value <= max;
  return typeof value === typeof normal;
}

const prefs = { ...DEFAULTS, rail: false, side: 232, files: false, filesWidth: 300, keys: {} }; // keys 只记改过的
try {
  let saved = JSON.parse(localStorage.getItem('prefs'));
  if (!saved) { // 旧版「外观」菜单存的
    const old = JSON.parse(localStorage.getItem('look')) ?? {};
    saved = { theme: old.theme, size: old.size, weight: { bold: '700', normal: '400' }[old.weight], ...{ mac: { cjk: 'hei' }, maple: { cjk: 'maple', latin: 'maple' } }[old.font] };
  }
  for (const key of Object.keys(ITEMS)) if (saved[key] !== undefined && valid(key, saved[key])) prefs[key] = saved[key];
  for (const key of ['rail', 'files']) prefs[key] = Boolean(saved[key]);
  if (saved.side >= 180 && saved.side <= 420) prefs.side = saved.side;
  if (saved.filesWidth >= 220 && saved.filesWidth <= 640) prefs.filesWidth = saved.filesWidth;
  for (const [action, chord] of Object.entries(saved.keys ?? {})) if (Object.hasOwn(KEYS, action) && typeof chord === 'string') prefs.keys[action] = chord;
} catch { /* 存坏了就用默认的 */ }
prefs.lang = langSetting;

function savePrefs() {
  try { localStorage.setItem('prefs', JSON.stringify(prefs)); } catch { /* 存不了就只管这一次 */ }
}
const keyFor = (action) => prefs.keys[action] ?? KEYS[action].key;

// ---------- 变成页面的样子 ----------

const systemDark = matchMedia('(prefers-color-scheme: dark)');
const themeName = () => prefs.theme === 'auto' ? (systemDark.matches ? 'dark' : 'light') : prefs.theme;
const theme = () => THEMES[themeName()];

const quoted = (names) => names.split(/[,，]/).map((name) => name.replace(/["'\\;{}]/g, '').trim()).filter(Boolean).map((name) => `"${name}"`).join(', ');
const family = (table, key, custom) => key === 'custom' ? quoted(custom) : table[key].family;
// 英文字体里没有的画线符号，先找等宽的补，再轮到中文字体
const fontFamily = () => [family(LATIN, prefs.latin, prefs.latinCustom), 'Menlo, Consolas, "DejaVu Sans Mono"', family(CJK, prefs.cjk, prefs.cjkCustom), 'monospace'].filter(Boolean).join(', ');

const ruler = document.createElement('canvas').getContext('2d');
function widthOf(text, font) {
  ruler.font = `${prefs.weight} 100px ${font}`;
  return ruler.measureText(text).width;
}
// 这台设备上有没有这款字体：垫两种宽窄不同的备用字体，有的话量出来都一样
const hasFont = (name) => {
  const wanted = name === 'ui-monospace' ? name : `"${name}"`;
  return ['serif', 'monospace'].some((other) => widthOf('mmiiWl0中', `${wanted}, ${other}`) !== widthOf('mmiiWl0中', other));
};

const ANSI = ['black', 'red', 'green', 'yellow', 'blue', 'magenta', 'cyan', 'white'];

function paintPage() {
  const root = document.documentElement;
  const { page, colors } = theme();
  Object.assign(root.dataset, { page, theme: themeName(), density: prefs.density });
  root.classList.toggle('ligatures', prefs.ligatures);
  const set = (name, value) => value === null ? root.style.removeProperty(name) : root.style.setProperty(name, value);
  set('--term', colors.background);
  set('--text', colors.foreground);
  set('--accent', prefs.accent === 'theme' ? null : page === 'dark' ? `color-mix(in srgb, ${prefs.accent} 65%, white)` : prefs.accent);
  set('--mono', fontFamily());
  set('--weight', prefs.weight);
  set('--wide', `${widthOf('中', fontFamily()) / 100}em`); // 一个汉字的宽度，卡片靠它把汉字撑到正好两格，表格才对得齐
  set('--size', `${prefs.size}px`);
  set('--line-height', prefs.line);
  set('--radius', `${prefs.radius}px`);
  set('--side', `${prefs.side}px`);
  set('--files', `${prefs.filesWidth}px`);
  ANSI.forEach((name, i) => {
    set(`--ansi${i}`, colors[name]);
    set(`--ansi${i + 8}`, colors[`bright${name[0].toUpperCase()}${name.slice(1)}`]);
  });
  document.querySelector('meta[name=theme-color]').content = getComputedStyle(root).getPropertyValue('--bar') || colors.background;
}
paintPage();

function termLook() {
  const { colors, contrast } = theme();
  return { theme: colors, minimumContrastRatio: contrast, fontFamily: fontFamily(), fontSize: prefs.size, fontWeight: prefs.weight,
    fontWeightBold: Math.max(700, Number(prefs.weight)), lineHeight: Math.max(1, prefs.line / DEFAULTS.line), cursorStyle: prefs.cursor, cursorBlink: prefs.blink };
}

// 桌面 App 能把 Mac「终端」里自带的 SF Mono 读出来，不用另外装
let systemFonts;
async function addSystemFonts() {
  for (const { weight, data } of await desktop?.fonts() ?? []) {
    try { document.fonts.add(await new FontFace('SF Mono Terminal', data, { weight }).load()); } catch { /* 这个文件浏览器不认 */ }
  }
}

// 要先下载好再交给终端，不然它会按备用字体量格子，字距就错了。其余的中文字是用到才下载的
async function loadFont() {
  await (systemFonts ??= addSystemFonts());
  const chosen = [LATIN[prefs.latin], CJK[prefs.cjk]].filter(({ css }) => css);
  await Promise.all(chosen.map(async ({ css, load }) => {
    const href = `/static/vendor/fonts/${css}`;
    if (!document.querySelector(`link[href="${href}"]`)) {
      await new Promise((resolve) => {
        document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href, onload: resolve, onerror: resolve }));
      });
    }
    await Promise.all([prefs.weight, 700].map((weight) => document.fonts.load(`${weight} 14px "${load}"`, 'W0中'))).catch(() => {});
  }));
  paintPage(); // 汉字宽度要等字体到了才量得准
}
