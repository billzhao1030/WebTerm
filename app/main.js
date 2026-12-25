'use strict';

// WebTerm 的桌面外壳：记住服务器地址，开一个窗口把网页装进去。终端都跑在服务器上，这里没有。
// 页面来自网络，所以它只拿得到 preload.js 里那几个函数，出不了沙箱，也去不了别的网站。

const { app, BrowserWindow, Menu, ipcMain, session, shell } = require('electron');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { addressToUrl, fingerprint, terminalFonts } = require('./lib');

const CONNECT = pathToFileURL(path.join(__dirname, 'connect.html')).href;
const isMac = process.platform === 'darwin';

if (!app.requestSingleInstanceLock()) app.quit();

// ---------- 记住的东西 ----------

const configFile = path.join(app.getPath('userData'), 'webterm.json');
// url 上次连的；recent 连过的；certs 你点过信任的证书：主机名 → 指纹
const config = { url: '', recent: [], certs: {}, bounds: { width: 1280, height: 820 }, maximized: false };
try { Object.assign(config, JSON.parse(fs.readFileSync(configFile, 'utf8'))); } catch { /* 第一次打开 */ }

function save() {
  fs.mkdirSync(path.dirname(configFile), { recursive: true });
  fs.writeFileSync(`${configFile}.tmp`, JSON.stringify(config, null, 2), { mode: 0o600 });
  fs.renameSync(`${configFile}.tmp`, configFile);
}

const hostOf = (url) => { try { return new URL(url).hostname; } catch { return ''; } };

// ---------- 证书 ----------

const rejected = new Map(); // 主机名 → 没通过检查的证书指纹，等你决定

// 自己签的证书系统不认。你点过信任的那一张放行，换了一张就重新问。
app.on('certificate-error', (event, _page, url, _error, { data }, done) => {
  event.preventDefault();
  const host = hostOf(url);
  const print = fingerprint(data);
  if (config.certs[host] !== print) rejected.set(host, print);
  done(config.certs[host] === print);
});

// ---------- 窗口 ----------

let win;
let notice = {}; // 连接页要说的话

function showConnect(next = {}) {
  notice = next;
  win.loadURL(CONNECT);
}

function connect(url) {
  notice = {};
  config.url = url;
  config.recent = [url, ...config.recent.filter((other) => other !== url)].slice(0, 5);
  save();
  win.loadURL(url).catch(() => {}); // 失败由 did-fail-load 处理
}

const openOutside = (url) => { if (/^https?:/.test(url)) shell.openExternal(url); };

function createWindow() {
  win = new BrowserWindow({
    ...config.bounds, minWidth: 480, minHeight: 320, title: 'WebTerm', backgroundColor: '#f3f4f7',
    icon: isMac ? undefined : path.join(__dirname, 'icon.png'),
    webPreferences: { preload: path.join(__dirname, 'preload.js'), sandbox: true, contextIsolation: true, nodeIntegration: false, spellcheck: false },
  });
  if (config.maximized) win.maximize();
  win.on('close', () => {
    config.bounds = win.getNormalBounds();
    config.maximized = win.isMaximized();
    save();
  });

  const page = win.webContents;
  page.setWindowOpenHandler(({ url }) => { openOutside(url); return { action: 'deny' }; });
  // 同一台机器的别的端口要放行：登录页在那里
  const stay = (event, url) => {
    if (url === CONNECT || (/^https?:/.test(url) && hostOf(url) === hostOf(config.url))) return;
    event.preventDefault();
    openOutside(url);
  };
  page.on('will-navigate', (event) => stay(event, event.url));
  page.on('will-redirect', (event) => stay(event, event.url));
  page.on('did-fail-load', (_event, code, reason, url, isMainFrame) => {
    if (!isMainFrame || code === -3 || url === CONNECT) return; // -3：被下一次跳转打断，不算失败
    const host = hostOf(url);
    const print = reason.startsWith('ERR_CERT') && rejected.get(host);
    if (print) showConnect({ cert: { host, print, changed: Boolean(config.certs[host]) } });
    else showConnect({ error: reason });
  });
  if (config.url) connect(config.url);
  else showConnect();
}

// ---------- 页面能叫我们做的事 ----------

const fromConnect = (event) => event.senderFrame?.url === CONNECT;

ipcMain.handle('connect:state', (event) => fromConnect(event) ? { url: config.url, recent: config.recent, ...notice } : null);
ipcMain.handle('connect:go', (event, address) => {
  if (!fromConnect(event)) return false;
  const url = addressToUrl(String(address));
  if (url) connect(url);
  return Boolean(url);
});
ipcMain.handle('connect:trust', (event) => {
  if (!fromConnect(event) || !notice.cert) return;
  config.certs[notice.cert.host] = notice.cert.print;
  connect(config.url);
});
ipcMain.on('servers', () => showConnect());
ipcMain.handle('fonts', () => isMac ? terminalFonts() : []);

// ---------- 启动 ----------

function buildMenu() {
  // Windows 和 Linux 上菜单会抢走 Ctrl+R、Ctrl+W、Alt 这些终端要用的键，干脆不要；换服务器在网页的设置里
  if (!isMac) return Menu.setApplicationMenu(null);
  const say = (zh, en) => /^zh\b/i.test(app.getLocale()) ? zh : en;
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    { role: 'appMenu' },
    { label: say('连接', 'Connection'), submenu: [{ label: say('换一台电脑…', 'Switch Computer…'), click: () => showConnect() }, { label: say('重新载入', 'Reload'), accelerator: 'Cmd+R', click: () => win.webContents.reload() }] },
    { role: 'editMenu' },
    { label: say('显示', 'View'), submenu: [{ role: 'togglefullscreen' }, { role: 'toggleDevTools' }] },
    { label: say('窗口', 'Window'), submenu: [{ role: 'minimize' }, { role: 'zoom' }, { role: 'front' }] }, // 没有「关闭」：⌘W 留给网页关终端
  ]));
}

app.on('second-instance', () => { if (win.isMinimized()) win.restore(); win.focus(); });
app.on('window-all-closed', () => app.quit());
app.whenReady().then(() => {
  session.defaultSession.setPermissionRequestHandler((_page, permission, done) => done(['clipboard-sanitized-write', 'fullscreen'].includes(permission)));
  buildMenu();
  createWindow();
});
