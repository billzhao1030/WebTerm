'use strict';

// 窄屏幕（手机）：一次只看一个终端，侧栏变成抽屉，文件栏占满全屏；键盘上没有的键排在底下。

function fitPhone() {
  document.body.classList.toggle('rail', prefs.rail && !narrow.matches);
  document.body.classList.remove('drawer');
  if (narrow.matches) {
    if (prefs.files) setFiles(false);
    showOne();
  } else if (dock.hasMaximizedGroup()) dock.exitMaximizedGroup();
}

// 分屏还留着，只是把正在用的那个放大；存布局时不带上，别的设备不受影响
function showOne() {
  if (narrow.matches && dock.activePanel && dock.groups.length > 1) dock.activePanel.api.maximize();
}

const setDrawer = (open) => document.body.classList.toggle('drawer', open);
$('#scrim').onclick = () => setDrawer(false);

const bar = $('#bar');
const barButton = (name, title, onclick) => el('button', { title, onclick }, icon(name));
const barTitle = el('b');
bar.append(barButton('menu', t`终端列表`, () => setDrawer(true)), barTitle,
  barButton('star', t`常用命令`, () => openSnippets(innerWidth, 50)), barButton('find', t`搜索输出`, () => finder.open()), barButton('folder', t`文件`, () => setFiles(true)), barButton('plus', t`新建终端`, () => createSession()));

function renderBar(unread) {
  barTitle.textContent = activeView()?.label ?? 'WebTerm';
  bar.classList.toggle('unread', unread > 0);
  keys.hidden = !activeView()?.term;
}

// ---------- 键盘上没有的键 ----------

let ctrlNext = false; // 点了 Ctrl，等下一个字
const keys = $('#keys');
const KEY_ROW = [['Esc', '\x1b'], ['Tab', '\t', 'Tab'], ['⇧Tab', '\x1b[Z'], ['Ctrl'], ['↑', 'A', 'ArrowUp'], ['↓', 'B', 'ArrowDown'], ['←', 'D'], ['→', 'C'], ['^C', '\x03']];
for (const [label, code, name] of KEY_ROW) {
  const button = el('button', { textContent: label, tabIndex: -1 });
  button.onpointerdown = (event) => event.preventDefault(); // 焦点不动，屏幕上的键盘才不会收起来
  button.onclick = () => {
    const view = activeView();
    if (!view?.term) return;
    if (!code) return setCtrl(!ctrlNext);
    // 在输入框里：↑ ↓ 翻历史、Tab 补全，和真键盘一样
    if (view.mode === 'idle') {
      if (name) view.composer.input.dispatchEvent(new KeyboardEvent('keydown', { key: name, bubbles: true, cancelable: true }));
      return;
    }
    view.send(/^[A-D]$/.test(code) ? `\x1b${view.term.modes.applicationCursorKeysMode ? 'O' : '['}${code}` : code);
  };
  if (!code) button.dataset.ctrl = '';
  keys.append(button);
}

function setCtrl(on) {
  ctrlNext = on;
  keys.querySelector('[data-ctrl]').setAttribute('aria-pressed', on);
}

// 终端要发出去的字先过这里
function withCtrl(text) {
  if (!ctrlNext || !/^[a-z@[\\\]^_ ]$/i.test(text)) return text;
  setCtrl(false);
  return String.fromCharCode(text.toUpperCase().charCodeAt(0) & 31);
}

// ---------- 手指和屏幕键盘 ----------

// 手指上下划 = 滚轮：历史在 tmux 里，xterm 自己没有可滚的
let finger = null;
$('#dock').addEventListener('touchstart', ({ touches, target }) => {
  finger = touches.length === 1 && target.closest('.term-screen') ? { y: touches[0].clientY, target: target.closest('.term-screen').querySelector('.xterm-screen') } : null;
}, { passive: true });
$('#dock').addEventListener('touchmove', (event) => {
  if (!finger?.target) return;
  event.preventDefault();
  const { clientX, clientY } = event.touches[0];
  const lines = Math.trunc((finger.y - clientY) / 18);
  if (!lines) return;
  finger.y -= lines * 18;
  for (let i = 0; i < Math.abs(lines); i++) finger.target.dispatchEvent(new WheelEvent('wheel', { deltaY: Math.sign(lines), deltaMode: 1, clientX, clientY, bubbles: true, cancelable: true }));
}, { passive: false });

// iPhone 弹出键盘时页面高度不变，下半截会被挡住，所以自己按看得见的高度来
if (window.visualViewport) {
  visualViewport.addEventListener('resize', () => {
    document.body.style.height = narrow.matches ? `${visualViewport.height}px` : '';
    if (narrow.matches) scrollTo(0, 0);
  });
}

narrow.addEventListener('change', fitPhone);
