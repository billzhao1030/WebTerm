'use strict';

// 最上面那一栏空着的地方，坐着几只小动物。都不动，只画一次，不费 CPU。放哪几只在设置里选，放在哪直接拖。
// 整排在栏的正中间。
// 坐在电脑前的会动：你打字的时候跟着敲，按一下键动一下手，停手就歇着。

const TOP_SCALE = 37 / 248; // 一倍大的时候，最高的那只（戴帽子的）有 37 像素
const TOP_GAP = 13; // 一倍大的时候，挨着的隔这么远

const painted = new Map(); // 每张只画一次
function sticker(name, size) {
  const [, , wide, tall] = STICKERS[name].box;
  const image = el('img', { alt: '', draggable: false, width: Math.round(wide * TOP_SCALE * size), height: Math.round(tall * TOP_SCALE * size) });
  const key = [name, size, devicePixelRatio].join();
  if (!painted.has(key)) painted.set(key, paintSvg(bubuSticker(STICKERS[name], TOP_SCALE * size * devicePixelRatio)));
  painted.get(key).then((url) => { image.src = url; });
  return image;
}

function typist(who, size) {
  const node = el('span', { className: 'typist' });
  const sheet = petSheet(who, Math.round(BUBU_TALL * TOP_SCALE * size));
  showPet(node, sheet, sheet.type[0]);
  return node;
}

function animal(kind, size) {
  const node = el('span');
  const sheet = petSheet(kind, 26 * size);
  showPet(node, sheet, sheet.stand[0]);
  return node;
}

// 能放的都在这里。名字存在大家的设置里，不要改
const TOP_PETS = {
  typeBubu: { label: t`Bubu 敲键盘`, draw: (size) => typist('bear', size) }, typeDudu: { label: t`Dudu 敲键盘`, draw: (size) => typist('panda', size) },
  kiss: { label: t`亲亲` }, bamboo: { label: t`啃竹子` }, tea: { label: t`喝奶茶` }, cookie: { label: t`吃饼干` }, peek: { label: t`趴着偷看` }, heart: { label: t`抱着爱心` }, scarf: { label: t`戴帽子和围巾` }, nap: { label: t`一起睡` },
  ...Object.fromEntries(Object.entries(PIXELS).map(([kind, { label }]) => [kind, { label, draw: (size) => animal(kind, size) }])),
};
const drawTop = (name, size) => TOP_PETS[name].draw?.(size) ?? sticker(name, size);
const topRow = () => prefs.topPlaces.filter(([name]) => Object.hasOwn(TOP_PETS, name));

function seat(home) {
  home.hidden = !topShown() || !home.closest('.top-row');
  home.replaceChildren(...(home.hidden ? [] : topRow()).map(([name]) => {
    const node = Object.assign(drawTop(name, Number(prefs.topScale)), { title: t`${TOP_PETS[name].label}。按住左右拖，换个位置` });
    node.dataset.pet = name;
    return node;
  }));
  spreadPets(home);
}

// 标签和右边的按钮之间是空的，从 low 到 high。center 是整条栏的正中间
function roomFor(home) {
  const empty = home.parentNode.querySelector('.dv-void-container');
  const low = empty.offsetLeft + 12;
  return { low, high: low + empty.offsetWidth - 24, center: home.clientWidth / 2, gap: TOP_GAP * prefs.topScale };
}

// 每一只放在哪。没拖过的一只挨一只，整排在正中间；拖过的记着离正中间多远。碰到标签或按钮就整排挪开
function spreadPets(home) {
  if (home.hidden || !home.childElementCount) return;
  const { low, high, center, gap } = roomFor(home);
  const spots = topRow().map(([name, x], i) => ({ node: home.children[i], x, wide: home.children[i].offsetWidth }));
  const placed = spots.filter(({ x }) => x !== null);
  for (const spot of placed) spot.left = center + spot.x * prefs.topScale - spot.wide / 2;
  const fresh = spots.filter(({ x }) => x === null);
  const width = fresh.reduce((sum, { wide }) => sum + wide + gap, 0);
  let left = placed.length ? Math.min(...placed.map((spot) => spot.left)) - width : center - (width - gap) / 2;
  for (const spot of fresh) {
    spot.left = left;
    left += spot.wide + gap;
  }
  // 太窄就从两头开始收，离中间远的先走
  const middle = (spot) => spot.left + spot.wide / 2;
  const row = spots.toSorted((a, b) => middle(a) - middle(b));
  const end = () => row.at(-1).left + row.at(-1).wide;
  while (row.length && end() - row[0].left > high - low) {
    const gone = center - middle(row[0]) > middle(row.at(-1)) - center ? row.shift() : row.pop();
    gone.node.style.visibility = 'hidden';
  }
  if (!row.length) return;
  const shift = placed.length ? 0 : center - (row[0].left + end()) / 2;
  const fit = Math.max(low - row[0].left, Math.min(shift, high - end()));
  for (const { node, left } of row) Object.assign(node.style, { left: `${Math.round(left + fit)}px`, visibility: '' });
}
const roomWatcher = new ResizeObserver((entries) => entries.forEach(({ target }) => spreadPets(target.parentNode.querySelector('.top-pets'))));

const topShown = () => (skinned(prefs) || prefs.pet !== 'none') && topRow().length > 0;

// 只有挨着窗口顶的那几组标签有。它们高一些，下面的还是一般高。分屏变了就用 findTop 重新看
function findTop(all) {
  const ceiling = $('#dock').getBoundingClientRect().top;
  document.querySelectorAll('.top-pets').forEach((home) => {
    const group = home.closest('.dv-groupview');
    const top = group.getBoundingClientRect().top - ceiling < 2;
    if (all !== true && top === group.classList.contains('top-row')) return;
    group.classList.toggle('top-row', top);
    seat(home);
  });
}
function dressTop() {
  document.documentElement.style.setProperty('--top-row', `${topShown() ? Math.max(52, Math.round(37 * prefs.topScale) + 4) : 52}px`);
  findTop(true);
}

function placeTop(row) {
  prefs.topPlaces = row;
  savePrefs();
  dressTop();
}

// 把一只的左边挪到 left。spots 是每一只现在在哪：{ name, left, wide }，挨着的往两边让，一共就 low 到 high 这么宽
function moveTop(spots, name, left, { low, high, center, gap }) {
  const me = spots.find((spot) => spot.name === name);
  me.left = left;
  const middle = (spot) => spot.left + spot.wide / 2;
  const row = spots.toSorted((a, b) => middle(a) - middle(b));
  const at = row.indexOf(me);
  const pushLeft = (row, limit) => row.toReversed().forEach((spot) => {
    spot.left = Math.min(spot.left, limit - spot.wide);
    limit = spot.left - gap;
  });
  const pushRight = (row, edge) => row.forEach((spot) => {
    spot.left = Math.max(spot.left, edge);
    edge = spot.left + spot.wide + gap;
  });
  pushLeft(row.slice(0, at), me.left - gap);
  pushRight(row.slice(at + 1), me.left + me.wide + gap);
  if (row.reduce((sum, { wide }) => sum + wide + gap, -gap) <= high - low) { // 放得下就别把谁挤没了
    pushLeft(row, high);
    pushRight(row, low);
  }
  return row.map((spot) => [spot.name, Math.round((middle(spot) - center) / prefs.topScale * 10) / 10]);
}

function dragTop(event) {
  const node = event.target.closest('[data-pet]');
  if (!node || event.button) return;
  event.stopPropagation(); // 不然 dockview 以为你要拖整组标签
  const home = node.parentNode;
  const room = roomFor(home);
  const { clientX, pointerId } = event;
  const from = node.offsetLeft;
  let to = from;
  node.setPointerCapture(pointerId);
  node.onpointermove = (move) => {
    if (!node.classList.contains('dragged') && Math.abs(move.clientX - clientX) < 4) return; // 手抖一下不算
    node.classList.add('dragged');
    to = Math.max(room.low, Math.min(room.high - node.offsetWidth, from + move.clientX - clientX));
    node.style.transform = `translateX(${to - from}px)`;
  };
  node.onpointerup = () => {
    node.onpointermove = null;
    if (!node.classList.contains('dragged')) return;
    const seen = [...home.children].filter((other) => other.style.visibility !== 'hidden');
    const spots = seen.map((other) => ({ name: other.dataset.pet, left: other.offsetLeft, wide: other.offsetWidth }));
    const names = new Set(spots.map(({ name }) => name));
    placeTop([...topRow().filter(([name]) => !names.has(name)), ...moveTop(spots, node.dataset.pet, to, room)]); // 收起来的那几只原样留着
  };
  node.onpointercancel = dressTop;
}

function seatPets(group) {
  const home = el('div', { className: 'top-pets', onpointerdown: dragTop, onmousedown: (event) => event.preventDefault() }); // 光标留在终端里
  const header = group.element.querySelector('.dv-tabs-and-actions-container');
  header.append(home);
  roomWatcher.observe(header.querySelector('.dv-void-container')); // 多了标签、窗口变窄，空的地方就变了
}

// 设置里选要哪几只
function petPicker() {
  const place = (row) => { placeTop(row); renderSettings(); };
  const on = new Set(topRow().map(([name]) => name));
  const missing = Object.keys(TOP_PETS).filter((name) => !on.has(name));
  const button = (name) => {
    const { label } = TOP_PETS[name];
    const node = el('button', { className: 'pet-choice', title: label, onclick: () => place(on.has(name) ? topRow().filter(([other]) => other !== name) : [[name, null], ...topRow()]) }, drawTop(name, 1));
    node.setAttribute('aria-label', label);
    node.setAttribute('aria-pressed', on.has(name));
    node.dataset.set = `topPlaces=${name}`;
    return node;
  };
  return el('div', {}, el('div', { className: 'choices' }, ...Object.keys(TOP_PETS).map(button)),
    el('div', { className: 'choices pet-tools' },
      el('button', { textContent: t`都放上`, disabled: !missing.length, onclick: () => place([...missing.map((name) => [name, null]), ...topRow()]) }),
      el('button', { textContent: t`都不要`, disabled: !on.size, onclick: () => place([]) }),
      el('button', { textContent: t`排整齐`, disabled: !on.size, onclick: () => place(topRow().map(([name]) => [name, null])) })));
}

let [strokes, struckAt, pause] = [0, 0, null];
function moveHands(typing) {
  const home = document.querySelector('.dv-active-group .top-pets:not([hidden])') ?? document.querySelector('.top-pets:not([hidden])');
  home?.querySelectorAll('.typist').forEach((node, i) => {
    node.style.backgroundPositionX = `${-node.sheet.type[typing ? 1 + (strokes + i) % 2 : 0] * node.sheet.width}px`;
  });
}
// 终端里打字，要等字从服务器回来才画。手和字一起动，屏幕只用画一遍；分开动就要画两遍
let waiting = null;
function strike() {
  if (!waiting) return;
  clearTimeout(waiting);
  waiting = null;
  moveHands(true);
  activeView()?.bar?.pet.type(strokes);
  clearTimeout(pause);
  pause = setTimeout(moveHands, TYPE_PAUSE, false);
}
window.addEventListener('keydown', ({ key, target, timeStamp }) => {
  if (calm.matches || /^(Shift|Control|Alt|Meta|CapsLock)$/.test(key) || timeStamp - struckAt < 60) return; // 按住不放的时候别太快
  struckAt = timeStamp;
  strokes++;
  waiting ??= setTimeout(strike, 100); // 打密码的时候没有字回来
  if (!target.closest?.('.xterm')) strike();
}, true);
