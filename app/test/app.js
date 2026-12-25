'use strict';

// 启动真的 App，用一个假服务器（只有网页，没有终端）走一遍连接的全过程。三个系统都能跑。
//   node test/app.js [--app 打包好的程序] [--shots 目录]
// 没有屏幕的 Linux 上加 --headless。

const { spawn, execFileSync } = require('node:child_process');
const assert = require('node:assert');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const http = require('node:http');
const https = require('node:https');
const os = require('node:os');
const path = require('node:path');
const { parseArgs } = require('node:util');

const { values: args } = parseArgs({ options: { app: { type: 'string' }, shots: { type: 'string' }, headless: { type: 'boolean' } } });
const STATIC = path.join(__dirname, '..', '..', 'static');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.woff2': 'font/woff2' };
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'webterm-app-'));
const sleep = (ms) => new Promise((resolve) => { setTimeout(resolve, ms); });

// ---------- 假服务器 ----------

function answer(request, response) {
  const { pathname } = new URL(request.url, 'http://x');
  const file = pathname === '/' ? 'index.html' : pathname.startsWith('/static/') ? decodeURIComponent(pathname.slice(8)) : null;
  if (file) {
    response.setHeader('Content-Type', TYPES[path.extname(file)] ?? 'application/octet-stream');
    return fs.createReadStream(path.join(STATIC, file)).on('error', () => response.writeHead(404).end()).pipe(response);
  }
  response.setHeader('Content-Type', 'application/json');
  const session = { name: 't1', title: '假终端', command: 'bash', cwd: '/home/me', own: true, attached: 0, windows: 1, created: 0 };
  response.end(pathname !== '/api/sessions' ? 'null' : JSON.stringify(request.method === 'POST' ? session : [session]));
}

// 只握手，够看出证书拦不拦 WebSocket
function upgrade(request, socket) {
  const accept = createHash('sha1').update(`${request.headers['sec-websocket-key']}258EAFA5-E914-47DA-95CA-C5AB0DC85B11`).digest('base64');
  socket.on('error', () => {}).write(`HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: ${accept}\r\n\r\n`);
}

async function listen(server, port = 0) {
  await new Promise((resolve, reject) => { server.once('error', reject).listen(port, '127.0.0.1', resolve); });
  return server.address().port;
}

async function shut(server) {
  const closed = new Promise((resolve) => { server.close(resolve); });
  server.closeAllConnections();
  server.unref();
  await Promise.race([closed, sleep(300)]); // 升级成 WebSocket 的连接不归它管，不等
}

function selfSigned(name) {
  const [key, cert] = [path.join(tmp, `${name}.key`), path.join(tmp, `${name}.pem`)];
  execFileSync('openssl', ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', key, '-out', cert, '-days', '2', '-subj', '/CN=webterm-test', '-addext', 'subjectAltName=IP:127.0.0.1'],
    { stdio: 'pipe', env: { ...process.env, MSYS_NO_PATHCONV: '1' } });
  return { key: fs.readFileSync(key), cert: fs.readFileSync(cert) };
}

// ---------- 操作 App ----------

class App {
  static async start() {
    const self = new App();
    const program = args.app ?? require('electron');
    const flags = ['--remote-debugging-port=0', `--user-data-dir=${path.join(tmp, 'data')}`];
    if (args.headless) flags.push('--ozone-platform=headless', '--disable-gpu');
    if (process.platform === 'linux') flags.push('--no-sandbox'); // 没装进系统的 Electron 在新版 Ubuntu 上开不了沙箱
    self.process = spawn(program, args.app ? flags : [path.join(__dirname, '..'), ...flags], { stdio: ['ignore', 'ignore', 'pipe'] });
    self.exited = new Promise((resolve) => { self.process.once('exit', resolve); });
    let log = '';
    const port = await new Promise((resolve, reject) => {
      self.process.stderr.on('data', (chunk) => {
        log += chunk;
        const found = log.match(/DevTools listening on ws:\/\/127\.0\.0\.1:(\d+)/);
        if (found) resolve(found[1]);
      });
      self.exited.then(() => reject(new Error(`App 自己退出了：\n${log}`)));
      setTimeout(() => reject(new Error(`App 45 秒没起来：\n${log}`)), 45000).unref();
    });
    let page;
    for (let i = 0; !page && i < 100; i++) {
      page = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(({ type }) => type === 'page');
      if (!page) await sleep(100);
    }
    self.ws = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((resolve, reject) => { self.ws.onopen = resolve; self.ws.onerror = reject; });
    self.waiting = new Map();
    self.ws.onmessage = ({ data }) => {
      const { id, result, error } = JSON.parse(data);
      self.waiting.get(id)?.(error ? { error } : result);
      self.waiting.delete(id);
    };
    if (args.headless) await self.cdp('Emulation.setDeviceMetricsOverride', { width: 1280, height: 820, deviceScaleFactor: 1, mobile: false });
    return self;
  }

  cdp(method, params = {}) {
    const id = this.next = (this.next ?? 0) + 1;
    return new Promise((resolve) => { this.waiting.set(id, resolve); this.ws.send(JSON.stringify({ id, method, params })); });
  }

  async js(expression) {
    const { result, exceptionDetails, error } = await this.cdp('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (error || exceptionDetails) return undefined; // 正在换页面
    return result.value;
  }

  async wait(expression, what, ms = 10000) {
    for (const end = Date.now() + ms; Date.now() < end; await sleep(50)) if (await this.js(expression)) return;
    await this.shot('failed');
    throw new Error(`等不到：${what}。现在是 ${await this.js('location.href + " | " + document.body.innerText.slice(0, 300)')}`);
  }

  async enterAddress(address) {
    await this.wait("location.protocol === 'file:' && !!document.querySelector('#address')?.oninput", '连接页');
    await this.js(`document.querySelector('#address').value = ${JSON.stringify(address)}; document.querySelector('#address').oninput(); document.querySelector('form').requestSubmit()`);
  }

  async shot(name) {
    if (!args.shots) return;
    fs.mkdirSync(args.shots, { recursive: true });
    const { data } = await this.cdp('Page.captureScreenshot');
    if (data) fs.writeFileSync(path.join(args.shots, `${process.platform}-${name}.png`), Buffer.from(data, 'base64'));
  }

  async quit() {
    this.cdp('Browser.close');
    await Promise.race([this.exited, sleep(5000).then(() => this.process.kill())]);
    await this.exited;
  }
}

const AT_TERMINALS = (origin) => `location.origin === ${JSON.stringify(origin)} && !!window.webterm?.dock?.()`;

async function main() {
  const first = selfSigned('first');
  const second = selfSigned('second');
  const plain = http.createServer(answer);
  const origin = `http://127.0.0.1:${await listen(plain)}`;
  let secure = https.createServer(first, answer).on('upgrade', upgrade);
  const securePort = await listen(secure);
  const secureOrigin = `https://127.0.0.1:${securePort}`;

  const step = async (name, run) => { const from = Date.now(); await run(); console.log(`ok   ${name}（${Date.now() - from} ms）`); };
  let app = await App.start();
  try {
    await step('第一次打开先问地址', async () => {
      await app.wait("location.protocol === 'file:' && document.querySelector('#error').hidden", '连接页');
      await app.shot('connect');
      await app.enterAddress('不是 地址');
      await app.wait("!document.querySelector('#error').hidden", '提示看不懂');
    });
    await step('填好地址就进去', async () => {
      await app.enterAddress(origin.slice(7));
      await app.wait(AT_TERMINALS(origin), '终端页');
      await app.wait("document.fonts.status === 'loaded'", '字体');
      await app.shot('terminals');
    });
    await step('网页拿不到多余的权限', async () => {
      assert.deepEqual(await app.js('[typeof connection, typeof require, typeof process, Object.keys(webtermApp).sort().join()]'), ['undefined', 'undefined', 'undefined', 'changeServer,fonts,notify,options,platform,setOption']);
    });
    await step('弹通知不会卡住 App', async () => {
      await app.js("void webtermApp.notify('WebTerm', 'test'); true");
      for (const end = Date.now() + 6000; Date.now() < end; await sleep(200)) { // 通知服务不回话的机器上，等它的时候也要能用
        const alive = await Promise.race([app.js('webtermApp.fonts().then(Array.isArray)'), sleep(1500)]);
        assert.equal(alive, true, 'App 没有反应');
      }
    });
    await step('App 自己的设置', async () => {
      await app.wait("typeof appOptions === 'object' && appOptions !== null", '读到设置');
      await app.js("openSettings('app'); true");
      await app.js("document.querySelector('[data-app=onTop]').click(); true");
      await app.wait('appOptions.onTop === true && document.querySelector("[data-app=onTop]").checked', '打开了');
      await app.shot('settings-app');
      assert.equal(await app.js('webtermApp.options().then((o) => o.login === null)'), process.platform === 'linux');
      await app.js("document.querySelector('[data-app=onTop]').click(); true");
      await app.wait('appOptions.onTop === false', '关掉了');
      await app.js("settingsDialog.close(); true");
    });
    await step('网页去不了别的网站', async () => {
      await app.js("location.href = 'ftp://example.invalid/'; true");
      await app.js("window.open('file:///'); true");
      await sleep(500);
      assert.equal(await app.js('location.origin'), origin);
    });
    if (process.platform === 'darwin') {
      await step('Mac：用上系统自带的 SF Mono，快捷键是 ⌘', async () => {
        await app.wait("[...document.fonts].some((font) => font.family.includes('SF Mono Terminal') && font.status === 'loaded')", 'SF Mono');
        console.log('     ', await app.js("[...document.fonts].filter((font) => font.family.includes('SF Mono')).map((font) => font.weight).join(' ')"));
        assert.equal(await app.js("keyFor('new') + keyFor('close')"), 'Meta+KeyTMeta+KeyW');
      });
    }
    await step('设置里能换一台电脑', async () => {
      await app.js("openSettings('app'); true");
      await app.shot('settings');
      await app.js("document.querySelector('#change-server').click(); true");
      await app.wait("location.protocol === 'file:'", '回到连接页');
    });
    await step('自己签的证书：先给你看指纹，信任了才连', async () => {
      await app.enterAddress(secureOrigin);
      await app.wait("location.protocol === 'file:' && !!document.querySelector('#cert') && !document.querySelector('#cert').hidden", '问要不要信任');
      await app.shot('certificate');
      assert.match(await app.js("document.querySelector('#cert code').textContent"), /^([0-9A-F]{2}:){31}[0-9A-F]{2}$/);
      await app.js("document.querySelector('#trust').click(); true");
      await app.wait(AT_TERMINALS(secureOrigin), '信任后的终端页');
      assert.equal(await app.js("new Promise((done) => { const ws = new WebSocket(`wss://${location.host}/ws`); ws.onopen = () => done('open'); ws.onerror = () => done('error'); })"), 'open');
    });
    await step('关掉再开，直接进去，不再问', async () => {
      await app.quit();
      app = await App.start();
      await app.wait(AT_TERMINALS(secureOrigin), '直接进终端页');
    });
    await step('证书被换了会拦下来', async () => {
      await app.quit();
      await shut(secure);
      secure = https.createServer(second, answer);
      await listen(secure, securePort);
      app = await App.start();
      await app.wait("document.querySelector('#cert')?.classList.contains('bad') && !document.querySelector('#cert').hidden", '证书变了的警告');
      await app.shot('certificate-changed');
    });
    await step('服务器没开时说清楚，开了自动连上', async () => {
      const { port } = new URL(origin);
      await shut(plain);
      await app.enterAddress(origin);
      await app.wait("['连不上', 'Cannot connect'].includes(document.querySelector('#error b')?.textContent) && !document.querySelector('#error').hidden", '连不上的提示');
      await app.shot('offline');
      await listen(plain, port);
      await app.wait(AT_TERMINALS(origin), '自动连上');
    });
  } finally {
    await app.quit();
    await shut(plain);
    await shut(secure);
    fs.rmSync(tmp, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  }
}

main().then(() => process.exit(0), (error) => { console.error(`FAIL ${error.stack}`); process.exit(1); });
