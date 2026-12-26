'use strict';

// 设置窗口和快捷键。有哪些设置在 prefs.js

async function setPrefs(change) {
  Object.assign(prefs, change);
  savePrefs();
  paintPage();
  dressPage();
  dressTop();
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

const PAGES = { look: t`外观`, font: t`字体`, term: t`终端`, tmux: 'tmux', files: t`文件`, news: t`提醒`, snippets: t`常用命令`, keys: t`快捷键`, access: t`访问`, app: 'App', help: t`帮助` };

function openSettings(page = settingsPage === 'help' ? 'look' : settingsPage) { // 帮助有自己的问号按钮
  settingsPage = page;
  renderSettings();
  if (page === 'access') loadAccess();
  if (page === 'snippets') loadSnippets().then(() => { if (settingsPage === 'snippets') renderSettings(); }, toastError);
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
  const body = settingsPage === 'keys' ? keysPage() : settingsPage === 'snippets' ? snippetsPage() : settingsPage === 'access' ? accessPage() : settingsPage === 'app' ? appPage() : settingsPage === 'help' ? helpPage() : itemsPage(SETTINGS[settingsPage].items);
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
  if (!['range', 'color'].includes(ITEMS[key].type)) renderSettings();
  else if (Object.hasOwn(SETTINGS.tmux.items, key)) {
    settingsDialog.querySelector('.bar-preview')?.replaceWith(statusPreview());
    dressBar(settingsDialog.querySelector('[data-set="bar=custom"] .bar-swatch'), 'custom');
  }
  if (['sideLoad', 'notify', 'fullAlert', 'fullAt', 'gpuAlert'].includes(key)) showGauge();
  if (key === 'sound' && value) ring(); // 先听听是什么声音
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
      if (['theme', 'autoLight', 'autoDark'].includes(key)) button.append(themeSwatch(option));
      if (key === 'accent' && option.startsWith('#')) {
        const dot = el('i', { className: 'swatch' });
        dot.style.background = option;
        button.append(dot);
      }
      if (key === 'latin' || key === 'cjk') button.style.fontFamily = (key === 'latin' ? LATIN : CJK)[option].family ?? '';
      if (key === 'weight') button.style.fontWeight = option;
      if (key === 'pet' && PETS[option]) button.append(petFace(option));
      if (key === 'bar') { button.append(el('span', { className: 'bar-swatch' })); dressBar(button.firstChild, option); }
      button.append(label);
      return button;
    }));
  }
  if (type === 'toggle') {
    const input = el('input', { type: 'checkbox', className: 'switch', checked: value, onchange: () => change(key, input.checked) });
    input.dataset.set = key;
    return input;
  }
  if (type === 'pets') return petPicker();
  if (type === 'text' || type === 'color') {
    const input = el('input', { type, value, spellcheck: false, onchange: () => change(key, input.value) });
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
  const { background, foreground, blue, green } = THEMES[name === 'auto' ? (systemDark.matches ? prefs.autoDark : prefs.autoLight) : name].colors;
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
  return [...(['look', 'font'].includes(settingsPage) ? [preview] : settingsPage === 'tmux' ? [statusPreview()] : []), ...rows, reset];
}

// ---------- 桌面 App 自己的设置，和公用的设置 ----------

let appOptions = null; // 新版的桌面 App 才有
desktop?.options?.().then((options) => { appOptions = options; });

function appSwitch(key, label, hint) {
  const input = el('input', { type: 'checkbox', className: 'switch', checked: appOptions[key], onchange: async () => { appOptions = await desktop.setOption(key, input.checked); renderSettings(); } });
  input.dataset.app = key;
  return el('div', { className: 'item' }, el('label', { textContent: label }), el('div', {}, input, ...(hint ? [el('p', { className: 'hint', textContent: hint })] : [])));
}

// 语言和快捷键不算：换了系统，键盘就不一样
const SHARED = Object.keys(ITEMS).filter((key) => key !== 'lang');

async function shareSettings() {
  await api('PUT', '/api/prefs', Object.fromEntries(SHARED.map((key) => [key, prefs[key]])));
  toast(t`存好了。在别的设备上打开这一页，点「用公用的设置」`, { ms: 5000 });
}
async function takeSettings() {
  const saved = await api('GET', '/api/prefs');
  if (!saved) return toast(t`还没有存过公用的设置`);
  await setPrefs(Object.fromEntries(SHARED.filter((key) => saved[key] !== undefined && valid(key, saved[key])).map((key) => [key, saved[key]])));
  renderSettings();
  toast(t`换成公用的设置了`);
}
const sharing = () => el('div', { className: 'item' }, el('label', { textContent: t`设备之间` }), el('div', {},
  el('div', { className: 'choices' },
    el('button', { textContent: t`把这台的设置存成公用的`, onclick: () => shareSettings().catch(toastError) }),
    el('button', { textContent: t`用公用的设置`, onclick: () => takeSettings().catch(toastError) })),
  el('p', { className: 'hint', textContent: t`每台设备各记各的设置。想让几台一样，就在一台上存，在别的上面用。语言和快捷键除外。` })));

const REPO = 'https://github.com/billzhao1030/WebTerm';

function appPage() {
  if (desktop) {
    return [
      el('p', { textContent: t`现在连着 ${location.host}` }),
      el('p', {}, el('button', { id: 'change-server', textContent: t`换一台电脑…`, onclick: () => desktop.changeServer() })),
      ...(appOptions ? [
        appSwitch('onTop', t`总在最前面`, t`别的窗口盖不住它`),
        ...(appOptions.login === null ? [] : [appSwitch('login', t`开机自动打开`)]),
      ] : []),
      sharing(),
    ];
  }
  const safari = /^((?!chrome|android|crios|edg).)*safari/i.test(navigator.userAgent);
  const steps = safari
    ? [t`点屏幕顶上菜单栏的「文件」`, t`选「添加到程序坞」，点「添加」`]
    : [t`点浏览器右上角的 ⋮ 菜单`, t`选「投放、保存和分享」`, t`选「将网页安装为应用」；没有这一项就选「创建快捷方式」，勾上「在窗口中打开」`];
  const standalone = matchMedia('(display-mode: standalone)').matches;
  return standalone ? [el('p', { textContent: t`现在就是 App 窗口。` }), sharing()] : [
    el('p', {}, t`Mac、Windows、Linux 都有安装包：`, el('a', { href: `${REPO}/releases/latest`, target: '_blank', rel: 'noopener', textContent: t`去下载` })),
    el('p', { textContent: t`不想下载，也可以让浏览器把这个网页装成 App，有自己的图标和窗口：` }),
    el('ol', {}, ...steps.map((text) => el('li', { textContent: text }))),
    el('p', { className: 'hint', textContent: t`下载的那个 App 里，⌘T、⌘W 这类平时被浏览器占着的键也能用。` }),
    sharing(),
  ];
}

// ---------- 访问：从哪些地址能打开，密码 ----------

let access = null; // /api/access 给的

function loadAccess() {
  return api('GET', '/api/access').then((got) => { access = got; if (settingsPage === 'access' && settingsDialog.open) renderSettings(); }, toastError);
}

function randomPassword() {
  const letters = 'abcdefghjkmnpqrstuvwxyz23456789'; // 和 login.py 一样，没有容易看错的 i l o 0 1
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return [0, 4, 8, 12].map((at) => Array.from(bytes.slice(at, at + 4), (b) => letters[b % letters.length]).join('')).join('-');
}

function passwordForm() {
  const field = (autocomplete) => el('input', { type: 'password', autocomplete, spellcheck: false, required: true });
  const current = field('current-password');
  const fresh = field('new-password');
  const again = field('new-password');
  const line = (label, input) => el('label', { className: 'field' }, el('span', { textContent: label }), input);
  const form = el('form', { className: 'password-form' },
    ...(access.local ? [] : [line(t`旧密码`, current)]),
    line(t`新密码`, fresh),
    line(t`再输一次`, again),
    el('div', { className: 'choices' },
      el('button', { type: 'submit', className: 'primary', textContent: t`改密码` }),
      el('button', { type: 'button', textContent: t`随机生成一个`, onclick: () => {
        fresh.value = again.value = randomPassword();
        fresh.type = again.type = 'text'; // 生成的要让你看见、记下来
        fresh.select();
      } })));
  form.onsubmit = async (event) => {
    event.preventDefault();
    if (fresh.value.length < access.min) return toast(t`新密码至少 ${access.min} 个字符`);
    if (fresh.value !== again.value) return toast(t`两次输的新密码不一样`);
    const button = form.querySelector('[type=submit]');
    button.disabled = true;
    try {
      await api('POST', '/api/password', { current: current.value, new: fresh.value });
      form.reset();
      fresh.type = again.type = 'password';
      toast(t`密码改好了。别的设备要用新密码重新登录`, { ms: 5000 });
    } catch (error) {
      toastError(error);
    } finally {
      button.disabled = false;
    }
  };
  return form;
}

function accessPage() {
  if (!access) return [el('p', { className: 'hint', textContent: t`正在读取…` })];
  const row = (title, ...body) => el('div', { className: 'item' }, el('label', { textContent: title }), el('div', {}, ...body));
  const hint = (text) => el('p', { className: 'hint', textContent: text });
  const encrypted = (url) => url.startsWith('https:'); // 不加密的是你自己的 Tailscale：它本来就加密，也只有你的设备在里面
  const addresses = access.addresses.map(({ url, tailscale }) => el('div', { className: 'address' },
    el('code', { textContent: url }), el('button', { textContent: t`复制`, onclick: () => copyText(url) }),
    ...(tailscale ? [el('span', { className: 'hint', textContent: encrypted(url) ? 'Tailscale' : t`Tailscale，不用密码` })] : [])));
  if (!access.login) {
    return addresses.length
      ? [row(t`打开的地址`, ...addresses, hint(t`只有你自己 Tailscale 里的设备能打开。想从局域网也能打开，在装了 WebTerm 的电脑上运行 ./autostart.sh on --lan。`))]
      : [row(t`别的设备`, hint(t`现在只有这台电脑自己能打开，不用密码。想从别的设备或 Tailscale 打开，在装了 WebTerm 的电脑上运行 ./autostart.sh on --lan。`))];
  }
  const password = access.login === 'password'
    ? [passwordForm(), hint(access.local ? t`在这台电脑上改，不用输旧密码。改完以后，别的设备都要用新密码重新登录。` : t`改完以后，别的设备都要用新密码重新登录，这一台不用。`)]
    : access.login === 'none' ? [hint(t`没有设密码：能连到这台电脑的设备都能进来。`)]
      : [hint(t`密码由 Port Board 统一管理，去那边改。`)];
  return [
    row(t`打开的地址`, ...addresses, hint(t`在别的设备的浏览器里打开。https 的证书是自己签的，第一次会有警告，选择继续就行。`)),
    row(t`密码`, ...password),
  ];
}

// ---------- 帮助 ----------

function helpPage() {
  const row = (title, ...body) => el('div', { className: 'item' }, el('label', { textContent: title }), el('div', {}, ...body));
  const say = (text) => el('p', { textContent: text });
  const link = (text, href) => el('a', { href, target: '_blank', rel: 'noopener', textContent: text });
  const press = (action) => chordLabel(keyFor(action)) || t`没设`;
  const onlyHere = ['127.0.0.1', 'localhost', '[::1]'].includes(location.hostname);
  return [
    say(t`WebTerm 让你在浏览器或 App 里用一台 Linux 或 Mac 电脑的终端。命令都在那台电脑上跑，断网、关掉网页、合上笔记本都不会停，换一台设备打开还是这些终端。`),
    row(t`在别的设备上打开`,
      el('div', { className: 'address' }, el('code', { textContent: location.origin }), el('button', { textContent: t`复制`, onclick: () => copyText(location.origin) })),
      el('p', { className: 'hint', textContent: onlyHere ? t`这个地址只有这台电脑自己能打开。想在别的设备上用，就在装了 WebTerm 的电脑上运行 ./autostart.sh on --lan，它会列出能用的地址。` : t`浏览器里打开它，或者填进 App。那台设备要能连到这台电脑，比如在同一个网络，或者同一个 Tailscale 里。` })),
    row(t`运行命令`, say(t`在底下打字，回车运行，Shift+回车换行，Tab 补全，↑ 翻以前的。每条命令一张卡片，鼠标移上去能复制输出、再跑一次。`)),
    row(t`离开和结束`, say(t`想离开就直接关掉网页，终端还在跑。点标签上的 × 才是结束那个终端，几秒内可以撤销。`)),
    row(t`多个终端`, say(t`${press('new')} 新建。把标签拖到另一个终端的边上，就并排；拖到中间，合成一组。双击名字改名。`)),
    row(t`白板`, say(t`${press('notes')} 打开。先在里面写好，再用 ${isMac ? '⌘' : 'Ctrl'}+回车填进终端。自动保存，所有设备共用。`)),
    row(t`文件`, say(t`${press('files')} 打开。点文件能看、能改，右键能下载、删除。把文件拖到终端上就是上传。`)),
    row(t`常用命令`, say(t`${press('snippets')} 或者右上角的星星，选一条就填进去。卡片上的星星能把那条命令存下来。`)),
    row(t`复制粘贴`, say(t`卡片里直接选字复制。占满屏幕的程序里，拖着选好，松手就复制了；程序自己占着鼠标的话，按住 ${isMac ? 'Option' : 'Shift'} 拖着选，再按 ${isMac ? '⌘C' : 'Ctrl+C'}。`)),
    row(t`提醒和监控`, say(t`长命令跑完、Claude Code 在等你，侧栏上会标一个橙点。点侧栏底下的 CPU、内存数字，打开系统监控。`)),
    row(t`你自己的 tmux`, say(t`用命令行开的 tmux 会话列在侧栏最下面，点一下就接上，关掉标签不会结束它。标签右边的三个按钮：加一格、关掉一格、全部等分。分栏的线能用鼠标拖。`),
      say(t`${press('window')} 切到那个号的窗口，下一个还没有的号就新建。${press('previousWindow')} 和 ${press('nextWindow')} 挨个换。`)),
    el('p', { className: 'links' }, link(t`完整的使用手册`, `${REPO}/blob/main/docs/guide${LANG === 'zh' ? '.zh-CN' : ''}.md`), link(t`遇到问题，去 GitHub 上说`, `${REPO}/issues`)),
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
  const previous = chord && Object.keys(KEYS).find((other) => other !== action && keyFor(other) === chord && !KEYS[other].tmux === !KEYS[action].tmux);
  if (previous) {
    prefs.keys[previous] = '';
    toast(t`「${KEYS[previous].label}」原来用的是 ${chordLabel(chord)}，现在空出来了`, { ms: 5000 });
  }
  prefs.keys[action] = chord;
  if (chord === KEYS[action].key) delete prefs.keys[action];
  savePrefs();
  renderSide();
}

const DIGITS = { go: /Digit[1-9]$/, window: /Digit\d$/ }; // 带数字的两个，tmux 的窗口从 0 开始
const numbered = (action, chord) => DIGITS[action] ? chord.replace(DIGITS[action], 'Digit#') : chord;

function record(event) {
  event.preventDefault();
  event.stopImmediatePropagation();
  if (event.code === 'Escape') { recording = null; return renderSettings(); }
  let chord = chordOf(event);
  if (!chord) return;
  if (DIGITS[recording]) {
    if (numbered(recording, chord) === chord) return toast(t`这个要带一个数字键，比如 ${chordLabel('Alt+Digit1')}`);
    chord = numbered(recording, chord);
  }
  const bare = !/^(Ctrl|Alt|Meta)\+/.test(chord) && !/F\d+$/.test(chord);
  if (bare) return toast(isMac ? t`要带上 ⌃ ⌥ ⌘，或者用 F1–F12，不然没法打字了` : t`要带上 Ctrl 或 Alt，或者用 F1–F12，不然没法打字了`);
  bindKey(recording, chord);
  recording = null;
  renderSettings();
}

dressPage();
dressTop();

document.addEventListener('keydown', (event) => {
  if (recording) return record(event);
  // Mac 上 ⌥N 这几个键是用来打重音符号的，也会报成 229，但不是输入法在打字
  const typing = event.isComposing || (event.keyCode === 229 && event.key !== 'Dead');
  if (typing || document.querySelector('dialog[open]')) return;
  const chord = chordOf(event);
  if (!chord) return;
  const matching = Object.keys(KEYS).filter((name) => keyFor(name) && keyFor(name) === numbered(name, chord));
  const action = (tmuxInFront() && !typingElsewhere() && matching.find((name) => KEYS[name].tmux)) || matching.find((name) => !KEYS[name].tmux);
  if (!action) return;
  event.preventDefault();
  event.stopImmediatePropagation();
  if (!event.repeat || ['next', 'previous', 'nextWindow', 'previousWindow', 'bigger', 'smaller'].includes(action)) ACTIONS[action](Number(event.code.slice(-1)));
}, true);

// 刚换了语言：接着停在设置里
if (sessionStorage.getItem('reopen') === 'settings') {
  sessionStorage.removeItem('reopen');
  openSettings();
}
