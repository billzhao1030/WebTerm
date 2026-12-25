'use strict';

const { X509Certificate } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');

const PORT = 8822;

// 你敲的地址 → 完整网址；看不懂就 ''。只写 IP 或机器名时补上 http 和 8822，服务器要 https 的话自己会跳过去
function addressToUrl(text) {
  const address = text.trim();
  const bare = !/^[a-z]+:\/\//i.test(address);
  try {
    const url = new URL(bare ? `http://${address}` : address);
    if (!/^https?:$/.test(url.protocol) || !url.hostname || url.username || url.password) return '';
    if (bare && !url.port) {
      if (url.hostname.endsWith('.ts.net')) url.protocol = 'https:'; // tailscale serve 出来的，走 443
      else if (!/:80\/?$/.test(address)) url.port = PORT;
    }
    return `${url.origin}/`;
  } catch {
    return '';
  }
}

const fingerprint = (pem) => new X509Certificate(pem).fingerprint256;

// SF Mono 是苹果的字体，不许随 App 发，但每台 Mac 的「终端」里都带着一份。读出来交给网页用。
const TERMINAL_FONTS = '/System/Applications/Utilities/Terminal.app/Contents/Resources/Fonts';
const WEIGHTS = { light: '300', regular: '400', medium: '500', semibold: '600', bold: '700', heavy: '800' };

function terminalFonts(directory = TERMINAL_FONTS) {
  let names = [];
  try { names = fs.readdirSync(directory); } catch { /* 这个版本的 macOS 换了地方 */ }
  return names.filter((name) => /^SF-?Mono.*\.(otf|ttf)$/i.test(name) && !/italic/i.test(name)).map((name) => ({
    weight: WEIGHTS[name.match(/-(\w+)\.\w+$/)?.[1].toLowerCase()] ?? '100 900', // 名字里没写粗细的是可变字体
    data: fs.readFileSync(path.join(directory, name)),
  }));
}

module.exports = { addressToUrl, fingerprint, terminalFonts };
