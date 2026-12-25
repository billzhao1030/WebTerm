'use strict';

// 跑完了、停下来等你了：侧栏标出来，标题上写个数，不在看的时候弹通知。看没看过每台设备各记各的。

const FRESH = 120; // 秒。更早的只标出来，不再弹
const canNotify = desktop ? Boolean(desktop.notify) : 'Notification' in window && isSecureContext;
const told = new Set(); // 这次打开页面以后已经弹过的
let seen = {};
try { seen = JSON.parse(localStorage.getItem('seen')) ?? {}; } catch { /* 当作都没看过 */ }

const looking = (address) => document.hasFocus() && activeView()?.name === address;
const wanted = ({ kind, seconds }) => kind === 'done' ? prefs.notifyWhat !== 'waiting' && seconds >= Number(prefs.long) : prefs.notifyWhat !== 'done';
const newsOf = (session) => prefs.notify && session.news && wanted(session.news) && !(seen[keyOf(session)] >= session.news.at) ? session.news : null;
const newsText = ({ kind, program, seconds }) => kind === 'done' ? t`${program} 跑完了，用了 ${duration(seconds)}` : t`${program} 停下来了，在等你`;
// 侧栏那一行窄，写短一点
const newsBrief = ({ kind, seconds }) => kind === 'done' ? t`跑完了 · ${duration(seconds)}` : t`在等你`;

function markSeen(session) {
  seen[keyOf(session)] = session.news.at;
  const alive = new Set(sessions.map(keyOf));
  seen = Object.fromEntries(Object.entries(seen).filter(([key]) => alive.has(key)));
  try { localStorage.setItem('seen', JSON.stringify(seen)); } catch { /* 存不了就只管这一次 */ }
}

// 每次拿到会话列表都会叫它
function checkNews() {
  for (const session of sessions) {
    const news = newsOf(session);
    if (!news) continue;
    if (looking(session.name)) { markSeen(session); continue; }
    const id = `${keyOf(session)} ${news.at}`;
    if (told.has(id)) continue;
    told.add(id);
    if (Date.now() / 1000 - news.at < FRESH) tell(session, news);
  }
}

// 两个音，自己合成，不用带声音文件
let audio;
function ring() {
  audio ??= new AudioContext();
  audio.resume();
  [[784, 0], [1047, 0.13]].forEach(([pitch, delay]) => {
    const [tone, volume, at] = [audio.createOscillator(), audio.createGain(), audio.currentTime + 0.02 + delay];
    tone.frequency.value = pitch;
    volume.gain.setValueAtTime(0, at);
    volume.gain.linearRampToValueAtTime(0.18, at + 0.01);
    volume.gain.exponentialRampToValueAtTime(0.001, at + 0.45);
    tone.connect(volume).connect(audio.destination);
    tone.start(at);
    tone.stop(at + 0.5);
  });
}

function tell(session, news) {
  if (prefs.sound) ring();
  const label = panelOf(session.name)?.view.content.label ?? (session.title || (session.own ? ownLabel(session.name, session.cwd) : bareName(session.name)));
  const go = () => { window.focus(); openSession(session.name, undefined, session); };
  if (document.hasFocus()) {
    toast(t`${label}：${newsText(news)}`, { button: t`去看看`, onClick: go, ms: 8000 });
  } else if (desktop?.notify) {
    desktop.notify(label, newsText(news)).then((clicked) => { if (clicked) go(); });
  } else if (canNotify && Notification.permission === 'granted') {
    const note = new Notification(label, { body: newsText(news), icon: '/static/icon-512.png', tag: keyOf(session) });
    note.onclick = () => { note.close(); go(); };
  }
}

// 看到它了就算看过
function readNews() {
  const session = sessions.find(({ name }) => looking(name));
  if (session && newsOf(session)) { markSeen(session); renderSide(); }
}
window.addEventListener('focus', readNews);

// 设置里「提醒」下面那一行：桌面通知现在行不行
function notifyNote() {
  const state = desktop ? (canNotify ? 'granted' : 'old') : !canNotify ? 'unsupported' : Notification.permission;
  if (state === 'default') {
    return el('button', { textContent: t`允许桌面通知`, onclick: async () => { await Notification.requestPermission(); renderSettings(); } });
  }
  return el('p', { className: 'hint', textContent: {
    unsupported: t`现在这个网址是 http，浏览器不给弹桌面通知，只在侧栏和标题上标出来。用 https 网址或者桌面 App 就能弹。`,
    old: t`这个 App 版本旧了，装一次新版就能弹桌面通知。`,
    denied: t`桌面通知被浏览器关掉了，要在网址左边的图标里打开。`,
    granted: t`桌面通知已经打开。`,
  }[state] });
}
