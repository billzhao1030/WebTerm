'use strict';

const $ = (selector) => document.querySelector(selector);
const RETRY = 5000;

const chinese = /^zh\b/i.test(navigator.language); // 跟随系统。连上以后网页有自己的语言设置
const say = (zh, en) => chinese ? zh : en;
if (!chinese) {
  document.documentElement.lang = 'en';
  for (const node of document.querySelectorAll('[data-en]')) node.textContent = node.dataset.en;
}

const REASONS = {
  ERR_CONNECTION_REFUSED: say('那台电脑在，但 WebTerm 没在跑，或者端口不对。', 'That computer is there, but WebTerm is not running, or the port is wrong.'),
  ERR_NAME_NOT_RESOLVED: say('找不到这个名字的电脑，检查一下有没有打错。', 'No computer has this name. Check the spelling.'),
  ERR_INTERNET_DISCONNECTED: say('这台电脑没有连上网络。', 'This computer is offline.'),
};
const UNREACHABLE = say('那台电脑没有回应。看看它开着没有，Tailscale 或 VPN 连上没有。', 'That computer did not answer. Check that it is on, and that Tailscale or your VPN is connected.');

let touched = false; // 开始改地址了，就不要再自动重试

async function go(address) {
  if (!await connection.go(address)) {
    $('#cert').hidden = true;
    showError(say('这个地址看不懂', 'Not a valid address'), say('写成 192.168.1.20、机器名，或者完整的 https://… 都行。', 'Use 192.168.1.20, a machine name, or a full https://… address.'));
  }
}

function showError(title, text) {
  $('#error b').textContent = title;
  $('#error p').textContent = text;
  $('#error').hidden = false;
}

connection.state().then(({ url, recent, error, cert }) => {
  $('#address').value = url;
  $('#address').select();
  if (error) {
    showError(say('连不上', 'Cannot connect'), `${REASONS[error] ?? UNREACHABLE} ${say('每 5 秒自动再试一次。', 'Trying again every 5 seconds.')}`);
    $('#error').title = error;
    setTimeout(() => { if (!touched) go(url); }, RETRY);
  }
  if (cert) {
    $('#cert').classList.toggle('bad', cert.changed);
    $('#cert b').textContent = cert.changed ? say('证书和上次不一样了', 'The certificate has changed') : say('第一次连这台电脑', 'First connection to this computer');
    $('#cert p').textContent = cert.changed
      ? say(`${cert.host} 换了一张证书。你自己重新生成过就没事，否则可能有人在中间冒充它，先别继续。新证书的指纹：`,
        `${cert.host} has a new certificate. That is fine if you made a new one yourself. Otherwise someone may be impersonating it, so do not continue. New fingerprint:`)
      : say(`${cert.host} 用的是自己签的证书，系统不认识它。是你自己的电脑就可以信任，以后不再问。指纹：`,
        `${cert.host} uses a self-signed certificate that the system does not know. If this is your own computer you can trust it, and you will not be asked again. Fingerprint:`);
    $('#cert code').textContent = cert.print;
    $('#trust').textContent = cert.changed ? say('是我换的，信任新证书', 'I changed it, trust the new one') : say('信任并连接', 'Trust and connect');
    $('#cert').hidden = false;
  }
  const others = recent.filter((other) => other !== url);
  $('#recent').hidden = !others.length;
  $('#recent').append(...others.map((other) => Object.assign(document.createElement('button'), { textContent: other, onclick: () => go(other) })));
});

$('#address').oninput = () => { touched = true; };
$('#trust').onclick = () => connection.trust();
$('form').onsubmit = (event) => { event.preventDefault(); go($('#address').value); };
