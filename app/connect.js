'use strict';

const $ = (selector) => document.querySelector(selector);
const RETRY = 5000;
const REASONS = {
  ERR_CONNECTION_REFUSED: '那台电脑在，但 WebTerm 没在跑，或者端口不对。',
  ERR_NAME_NOT_RESOLVED: '找不到这个名字的电脑，检查一下有没有打错。',
  ERR_INTERNET_DISCONNECTED: '这台电脑没有连上网络。',
};
const UNREACHABLE = '那台电脑没有回应。看看它开着没有，Tailscale 或 VPN 连上没有。';

let touched = false; // 开始改地址了，就不要再自动重试

async function go(address) {
  if (!await connection.go(address)) {
    $('#cert').hidden = true;
    showError('这个地址看不懂', '写成 192.168.1.20、机器名，或者完整的 https://… 都行。');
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
    showError('连不上', `${REASONS[error] ?? UNREACHABLE} 每 5 秒自动再试一次。`);
    $('#error').title = error;
    setTimeout(() => { if (!touched) go(url); }, RETRY);
  }
  if (cert) {
    $('#cert').classList.toggle('bad', cert.changed);
    $('#cert b').textContent = cert.changed ? '证书和上次不一样了' : '第一次连这台电脑';
    $('#cert p').textContent = cert.changed
      ? `${cert.host} 换了一张证书。你自己重新生成过就没事，否则可能有人在中间冒充它，先别继续。新证书的指纹：`
      : `${cert.host} 用的是自己签的证书，系统不认识它。是你自己的电脑就可以信任，以后不再问。指纹：`;
    $('#cert code').textContent = cert.print;
    $('#trust').textContent = cert.changed ? '是我换的，信任新证书' : '信任并连接';
    $('#cert').hidden = false;
  }
  const others = recent.filter((other) => other !== url);
  $('#recent').hidden = !others.length;
  $('#recent').append(...others.map((other) => Object.assign(document.createElement('button'), { textContent: other, onclick: () => go(other) })));
});

$('#address').oninput = () => { touched = true; };
$('#trust').onclick = () => connection.trust();
$('form').onsubmit = (event) => { event.preventDefault(); go($('#address').value); };
