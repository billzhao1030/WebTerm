'use strict';

// 设置窗口和快捷键。有哪些设置在 prefs.js

async function setPrefs(change) {
  Object.assign(prefs, change);
  savePrefs();
  paintPage();
  dock.updateOptions({ theme: dockTheme() });
  renderSide();
  showHidden();
  renderFiles();
  await loadFont();
  views().forEach((view) => view.restyle());
}

systemDark.addEventListener('change', () => { if (prefs.theme === 'auto') setPrefs({}); });

// ---------- 设置窗口 ----------

const settingsDialog = $('#settings');
let settingsPage = 'look';

const PAGES = { look: t`外观`, font: t`字体`, term: t`终端`, keys: t`快捷键`, app: 'App' };

function openSettings(page = settingsPage) {
  settingsPage = page;
  renderSettings();
  if (!settingsDialog.open) settingsDialog.showModal();
}
settingsDialog.onclose = () => { recording = null; focusActive(); };
settingsDialog.onpointerdown = ({ target }) => { if (target === settingsDialog) settingsDialog.close(); }; // 点窗口外面

function renderSettings() {
  const top = settingsDialog.querySelector('section')?.scrollTop ?? 0;
  const nav = el('nav', {}, el('h2', { textContent: t`设置` }), ...Object.entries(PAGES).map(([page, title]) => {
    const button = el('button', { textContent: title, onclick: () => { recording = null; openSettings(page); settingsDialog.querySelector('section').scrollTop = 0; } });
    button.dataset.page = page;
    button.setAttribute('aria-current', page === settingsPage);
    return button;
  }));
  const body = settingsPage === 'keys' ? keysPage() : settingsPage === 'app' ? appPage() : itemsPage(SETTINGS[settingsPage].items);
  settingsDialog.replaceChildren(nav, el('section', {}, el('h3', { textContent: PAGES[settingsPage] }), ...body),
    el('button', { className: 'done', textContent: '×', title: t`关闭`, onclick: () => settingsDialog.close() }));
  settingsDialog.querySelector('section').scrollTop = top;
}

async function change(key, value) {
  if (key === 'lang') { // 每句话都在画的时候就定了，重新载入最省事。终端在服务器上，不受影响
    prefs.lang = value;
    savePrefs();
    await saveLayout();
    sessionStorage.setItem('reopen', 'settings');
    return location.reload();
  }
  const done = setPrefs({ [key]: value });
  if (ITEMS[key].type !== 'range') renderSettings();
  await done;
  settingsDialog.querySelectorAll('.missing-font').forEach((node) => node.replaceWith(fontNote(node.dataset.for)));
}

function control(key, { type, options, min, max, step, unit }) {
  const value = prefs[key];
  if (type === 'choice') {
    return el('div', { className: 'choices' }, ...Object.entries(options).map(([option, label]) => {
      const button = el('button', { onclick: () => change(key, option) });
      button.setAttribute('aria-pressed', value === option);
      button.dataset.set = `${key}=${option}`;
      if (key === 'theme') button.append(themeSwatch(option));
      if (key === 'accent' && option !== 'theme') {
        const dot = el('i', { className: 'swatch' });
        dot.style.background = option;
        button.append(dot);
      }
      if (key === 'latin' || key === 'cjk') button.style.fontFamily = (key === 'latin' ? LATIN : CJK)[option].family ?? '';
      if (key === 'weight') button.style.fontWeight = option;
      button.append(label);
      return button;
    }));
  }
  if (type === 'toggle') {
    const input = el('input', { type: 'checkbox', className: 'switch', checked: value, onchange: () => change(key, input.checked) });
    input.dataset.set = key;
    return input;
  }
  if (type === 'text') {
    const input = el('input', { type: 'text', value, spellcheck: false, onchange: () => change(key, input.value) });
    input.dataset.set = key;
    return input;
  }
  const digits = step < 1 ? 2 : 0;
  const shown = el('output', { textContent: value.toFixed(digits) + unit });
  const input = el('input', { type: 'range', min, max, step, value, oninput: () => { shown.textContent = input.valueAsNumber.toFixed(digits) + unit; change(key, input.valueAsNumber); } });
  input.dataset.set = key;
  return el('div', { className: 'slider' }, input, shown);
}

function themeSwatch(name) {
  const { background, foreground, blue, green } = THEMES[name === 'auto' ? (systemDark.matches ? 'dark' : 'light') : name].colors;
  const box = el('span', { className: 'theme-swatch' }, ...[blue, foreground, green].map((color, i) => {
    const bar = el('i');
    bar.style.cssText = `background:${color};width:${[40, 70, 55][i]}%`;
    return bar;
  }));
  box.style.background = background;
  return box;
}

// 选的字体这台设备上没有时，说清楚现在看到的是什么
function fontNote(key) {
  const custom = prefs[`${key}Custom`];
  const { needs, instead } = (key === 'latin' ? LATIN : CJK)[prefs[key]];
  let text = '';
  if (prefs[key] === 'custom') {
    const names = custom.split(/[,，]/).map((name) => name.trim()).filter(Boolean);
    if (names.length && !names.some(hasFont)) text = t`这台设备上没找到这款字体，检查一下名字。`;
  } else if (needs && !needs.some(hasFont)) {
    text = t`这台设备的浏览器里没有它，现在显示的是 ${instead}。在 Mac 上可以从 developer.apple.com/fonts 装一份。`;
  }
  const node = el('p', { className: 'hint missing-font', textContent: text, hidden: !text });
  node.dataset.for = key;
  return node;
}

function itemsPage(items) {
  const rows = Object.entries(items).filter(([, { when }]) => !when || when(prefs)).map(([key, item]) =>
    el('div', { className: 'item' }, el('label', { textContent: item.label }), el('div', {}, control(key, item),
      ...(item.hint ? [el('p', { className: 'hint', textContent: item.hint })] : []),
      ...(key === 'latin' || key === 'cjk' ? [fontNote(key)] : []),
      ...(key === 'notify' && prefs.notify ? [notifyNote()] : []))));
  const preview = el('pre', { className: 'preview', textContent: t`~/项目 $ python train.py --epochs 10\n正在加载模型，已完成 83%（耗时 1.2 秒）\n0O 1lI {} [] => != 永和九年，岁在癸丑` });
  const reset = el('button', { className: 'reset', textContent: t`这一页恢复默认`, onclick: () => {
    setPrefs(Object.fromEntries(Object.keys(items).filter((key) => key !== 'lang').map((key) => [key, DEFAULTS[key]])));
    renderSettings();
  } });
  return [...(settingsPage === 'term' ? [] : [preview]), ...rows, reset];
}

const DOWNLOAD = 'https://github.com/billzhao1030/WebTerm/releases/latest';

function appPage() {
  if (desktop) {
    return [
      el('p', { textContent: t`现在连着 ${location.host}` }),
      el('button', { className: 'reset', textContent: t`换一台电脑…`, onclick: () => desktop.changeServer() }),
    ];
  }
  const safari = /^((?!chrome|android|crios|edg).)*safari/i.test(navigator.userAgent);
  const steps = safari
    ? [t`点屏幕顶上菜单栏的「文件」`, t`选「添加到程序坞」，点「添加」`]
    : [t`点浏览器右上角的 ⋮ 菜单`, t`选「投放、保存和分享」`, t`选「将网页安装为应用」；没有这一项就选「创建快捷方式」，勾上「在窗口中打开」`];
  const standalone = matchMedia('(display-mode: standalone)').matches;
  return standalone ? [el('p', { textContent: t`现在就是 App 窗口。` })] : [
    el('p', {}, t`Mac、Windows、Linux 都有安装包：`, el('a', { href: DOWNLOAD, target: '_blank', rel: 'noopener', textContent: t`去下载` })),
    el('p', { textContent: t`不想下载，也可以让浏览器把这个网页装成 App，有自己的图标和窗口：` }),
    el('ol', {}, ...steps.map((text) => el('li', { textContent: text }))),
    el('p', { className: 'hint', textContent: t`下载的那个 App 里，⌘T、⌘W 这类平时被浏览器占着的键也能用。` }),
  ];
}

// ---------- 快捷键 ----------

let recording = null; // 正在等你按键的那个动作

function keysPage() {
  const rows = Object.entries(KEYS).map(([action, { label }]) => {
    const chord = keyFor(action);
    const button = el('button', { className: 'chord', textContent: recording === action ? t`按下新的快捷键…` : chord ? chordLabel(chord) : t`没设`, onclick: () => { recording = recording === action ? null : action; renderSettings(); } });
    button.dataset.key = action;
    button.classList.toggle('recording', recording === action);
    button.classList.toggle('unset', !chord && recording !== action);
    const bind = (value) => { bindKey(action, value); renderSettings(); };
    return el('div', { className: 'item key' }, el('label', { textContent: label }), el('div', {}, button,
      ...(chord ? [el('button', { className: 'quiet', textContent: t`去掉`, onclick: () => bind('') })] : []),
      ...(chord !== KEYS[action].key ? [el('button', { className: 'quiet', textContent: t`恢复默认`, onclick: () => bind(KEYS[action].key) })] : [])));
  });
  return [
    el('p', { className: 'hint', textContent: t`点一下右边的键，再按下你想要的组合。Esc 取消。设过的组合终端里的程序就收不到了。` }),
    ...rows,
    el('button', { className: 'reset', textContent: t`全部恢复默认`, onclick: () => { prefs.keys = {}; savePrefs(); renderSettings(); renderSide(); } }),
  ];
}

// 一个组合只归一个动作，抢过来的话原来那个就空了
function bindKey(action, chord) {
  const previous = chord && Object.keys(KEYS).find((other) => other !== action && keyFor(other) === chord);
  if (previous) {
    prefs.keys[previous] = '';
    toast(t`「${KEYS[previous].label}」原来用的是 ${chordLabel(chord)}，现在空出来了`, { ms: 5000 });
  }
  prefs.keys[action] = chord;
  if (chord === KEYS[action].key) delete prefs.keys[action];
  savePrefs();
  renderSide();
}

const numbered = (chord) => chord.replace(/Digit[1-9]$/, 'Digit#');

function record(event) {
  event.preventDefault();
  event.stopImmediatePropagation();
  if (event.code === 'Escape') { recording = null; return renderSettings(); }
  let chord = chordOf(event);
  if (!chord) return;
  if (recording === 'go') {
    if (numbered(chord) === chord) return toast(t`这个要带一个数字键，比如 ${chordLabel('Alt+Digit1')}`);
    chord = numbered(chord);
  }
  const bare = !/^(Ctrl|Alt|Meta)\+/.test(chord) && !/F\d+$/.test(chord);
  if (bare) return toast(isMac ? t`要带上 ⌃ ⌥ ⌘，或者用 F1–F12，不然没法打字了` : t`要带上 Ctrl 或 Alt，或者用 F1–F12，不然没法打字了`);
  bindKey(recording, chord);
  recording = null;
  renderSettings();
}

document.addEventListener('keydown', (event) => {
  if (recording) return record(event);
  // Mac 上 ⌥N 这几个键是用来打重音符号的，也会报成 229，但不是输入法在打字
  const typing = event.isComposing || (event.keyCode === 229 && event.key !== 'Dead');
  if (typing || document.querySelector('dialog[open]')) return;
  const chord = chordOf(event);
  if (!chord) return;
  const action = Object.keys(KEYS).find((name) => { const key = keyFor(name); return key && (key === chord || (name === 'go' && key === numbered(chord))); });
  if (!action) return;
  event.preventDefault();
  event.stopImmediatePropagation();
  if (!event.repeat || ['next', 'previous', 'bigger', 'smaller'].includes(action)) ACTIONS[action](Number(event.code.slice(-1)));
}, true);

// 刚换了语言：接着停在设置里
if (sessionStorage.getItem('reopen') === 'settings') {
  sessionStorage.removeItem('reopen');
  openSettings();
}
