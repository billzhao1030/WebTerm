'use strict';

// 最上面那一栏空着的地方，坐着几只 Bubu 和 Dudu。都不动，只画一次，不费 CPU。
// 右边坐在电脑前的两只，你打字的时候跟着敲：按一下键动一下手，停手就歇着。

const TOP_SCALE = 37 / 248; // 栏高 38 像素，最高的那只（戴帽子的）正好放下
const topPets = () => skinned(prefs) || prefs.pet !== 'none' ? prefs.topPets : 'none';

const painted = new Map(); // 每张只画一次
function sticker(index) {
  const [, , wide, tall] = STICKERS[index].box;
  const image = el('img', { alt: '', width: Math.round(wide * TOP_SCALE), height: Math.round(tall * TOP_SCALE) });
  const key = [index, devicePixelRatio].join();
  if (!painted.has(key)) painted.set(key, paintSvg(bubuSticker(STICKERS[index], TOP_SCALE * devicePixelRatio)));
  painted.get(key).then((url) => { image.src = url; });
  return image;
}

function typist(who) {
  const node = el('span', { className: 'typist' });
  const sheet = petSheet(who, Math.round(BUBU_TALL * TOP_SCALE));
  showPet(node, sheet, sheet.type[0]);
  return node;
}

// 从右往左放，放不下的不出来（见 style.css）
function seat(home) {
  const kind = topPets();
  home.hidden = kind === 'none';
  home.replaceChildren(...(home.hidden ? [] : ['panda', 'bear'].map(typist)), ...(kind === 'all' ? STICKERS.map((_, i) => sticker((i + home.first) % STICKERS.length)) : []));
}
const dressTop = () => document.querySelectorAll('.top-pets').forEach(seat);

let groups = 0;
function seatPets(group) {
  const home = Object.assign(el('div', { className: 'top-pets' }), { first: groups++ * 3 }); // 分屏的时候，每一栏从不同的开始放
  group.element.querySelector('.dv-void-container').append(home);
  seat(home);
}

let [strokes, struckAt, pause] = [0, 0, null];
function moveHands(typing) {
  document.querySelectorAll('.dv-active-group .typist').forEach((node, i) => {
    node.style.backgroundPositionX = `${-node.sheet.type[typing ? 1 + (strokes + i) % 2 : 0] * node.sheet.width}px`;
  });
}
window.addEventListener('keydown', ({ key, timeStamp }) => {
  if (calm.matches || /^(Shift|Control|Alt|Meta|CapsLock)$/.test(key) || timeStamp - struckAt < 60) return; // 按住不放的时候别太快
  struckAt = timeStamp;
  strokes++;
  moveHands(true);
  activeView()?.bar?.pet.type(strokes);
  clearTimeout(pause);
  pause = setTimeout(moveHands, TYPE_PAUSE, false);
}, true);
