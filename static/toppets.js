'use strict';

// 最上面那一栏空着的地方，坐着几只小动物。都不动，只画一次，不费 CPU。放哪几只在设置里选，放在哪直接拖。
// 坐在电脑前的会动：你打字的时候跟着敲，按一下键动一下手，停手就歇着。

const TOP_SCALE = 37 / 248; // 栏高 38 像素，最高的那只（戴帽子的）正好放下
const TOP_GAP = 13; // 没拖过的，隔这么远

const painted = new Map(); // 每张只画一次
function sticker(name) {
  const [, , wide, tall] = STICKERS[name].box;
  const image = el('img', { alt: '', draggable: false, width: Math.round(wide * TOP_SCALE), height: Math.round(tall * TOP_SCALE) });
  const key = [name, devicePixelRatio].join();
  if (!painted.has(key)) painted.set(key, paintSvg(bubuSticker(STICKERS[name], TOP_SCALE * devicePixelRatio)));
  painted.get(key).then((url) => { image.src = url; });
  return image;
}

function typist(who) {
  const node = el('span', { className: 'typist' });
  const sheet = petSheet(who, Math.round(BUBU_TALL * TOP_SCALE));
  showPet(node, sheet, sheet.type[0]);
  return node;
}

function animal(kind) {
  const node = el('span');
  const sheet = petSheet(kind, 26);
  showPet(node, sheet, sheet.stand[0]);
  return node;
}

// 能放的都在这里。名字存在大家的设置里，不要改
const TOP_PETS = {
  typeBubu: { label: t`Bubu 敲键盘`, draw: () => typist('bear') }, typeDudu: { label: t`Dudu 敲键盘`, draw: () => typist('panda') },
  kiss: { label: t`亲亲` }, bamboo: { label: t`啃竹子` }, tea: { label: t`喝奶茶` }, cookie: { label: t`吃饼干` }, peek: { label: t`趴着偷看` }, heart: { label: t`抱着爱心` }, scarf: { label: t`戴帽子和围巾` }, nap: { label: t`一起睡` },
  ...Object.fromEntries(Object.entries(PIXELS).map(([kind, { label }]) => [kind, { label, draw: () => animal(kind) }])),
};
const drawTop = (name) => TOP_PETS[name].draw?.() ?? sticker(name);
const topRow = () => prefs.topRow.filter(([name]) => Object.hasOwn(TOP_PETS, name));

// 从右往左放，放不下的不出来（见 style.css）
function seat(home) {
  home.hidden = !skinned(prefs) && prefs.pet === 'none';
  home.replaceChildren(...(home.hidden ? [] : topRow()).map(([name, gap]) => {
    const node = Object.assign(drawTop(name), { title: t`${TOP_PETS[name].label}。按住左右拖，换个位置` });
    node.dataset.pet = name;
    node.style.marginRight = `${gap}px`;
    return node;
  }));
}
const dressTop = () => document.querySelectorAll('.top-pets').forEach(seat);

function placeTop(row) {
  prefs.topRow = row;
  savePrefs();
  dressTop();
}

// 把一只挪到离右边 right 像素的地方。spots 是每一只现在在哪：{ name, right, wide }，挨着的往两边让
function moveTop(spots, name, right) {
  const me = spots.find((spot) => spot.name === name);
  me.right = right;
  const middle = (spot) => spot.right + spot.wide / 2;
  const row = spots.toSorted((a, b) => middle(a) - middle(b));
  for (let i = row.indexOf(me) - 1; i >= 0; i--) row[i].right = Math.min(row[i].right, row[i + 1].right - TOP_GAP - row[i].wide);
  let end = 0; // 右边让到头了，就一起往左
  return row.map((spot, i) => {
    const from = Math.round(Math.max(spot.right, i ? end + TOP_GAP : 0));
    const gap = from - end;
    end = from + spot.wide;
    return [spot.name, gap];
  });
}

function dragTop(event) {
  const node = event.target.closest('[data-pet]');
  if (!node || event.button) return;
  event.stopPropagation(); // 不然 dockview 以为你要拖整组标签
  const home = node.parentNode;
  const { clientX, pointerId } = event;
  let end = 0;
  const spots = topRow().map(([name, gap], i) => {
    const wide = home.children[i].offsetWidth;
    const right = end + gap;
    end = right + wide;
    return { name, right, wide };
  });
  const { right, wide } = spots.find(({ name }) => name === node.dataset.pet);
  let to = right;
  node.setPointerCapture(pointerId);
  node.onpointermove = (move) => {
    if (!node.classList.contains('dragged') && Math.abs(move.clientX - clientX) < 4) return; // 手抖一下不算
    node.classList.add('dragged');
    to = Math.min(home.clientWidth - wide, Math.max(0, right + clientX - move.clientX));
    node.style.transform = `translateX(${right - to}px)`;
  };
  node.onpointerup = () => { node.onpointermove = null; if (node.classList.contains('dragged')) placeTop(moveTop(spots, node.dataset.pet, to)); };
  node.onpointercancel = dressTop;
}

function seatPets(group) {
  const home = el('div', { className: 'top-pets', onpointerdown: dragTop, onmousedown: (event) => event.preventDefault() }); // 光标留在终端里
  group.element.querySelector('.dv-void-container').append(home);
  seat(home);
}

// 设置里选要哪几只
function petPicker() {
  const place = (row) => { placeTop(row); renderSettings(); };
  const on = new Set(topRow().map(([name]) => name));
  const missing = Object.keys(TOP_PETS).filter((name) => !on.has(name));
  const button = (name) => {
    const { label } = TOP_PETS[name];
    const node = el('button', { className: 'pet-choice', title: label, onclick: () => place(on.has(name) ? takeOff(name) : [...topRow(), [name, TOP_GAP]]) }, drawTop(name));
    node.setAttribute('aria-label', label);
    node.setAttribute('aria-pressed', on.has(name));
    node.dataset.set = `topRow=${name}`;
    return node;
  };
  return el('div', {}, el('div', { className: 'choices' }, ...Object.keys(TOP_PETS).map(button)),
    el('div', { className: 'choices pet-tools' },
      el('button', { textContent: t`都放上`, disabled: !missing.length, onclick: () => place([...topRow(), ...missing.map((name) => [name, TOP_GAP])]) }),
      el('button', { textContent: t`都不要`, disabled: !on.size, onclick: () => place([]) }),
      el('button', { textContent: t`排整齐`, disabled: !on.size, onclick: () => place(topRow().map(([name], i) => [name, i ? TOP_GAP : 0])) })));
}

// 拿掉一只，别的留在原地
function takeOff(name) {
  const row = topRow();
  const i = row.findIndex(([other]) => other === name);
  const wide = document.querySelector(`.top-pets [data-pet=${name}]`)?.offsetWidth ?? 0;
  if (row[i + 1]) row[i + 1] = [row[i + 1][0], row[i][1] + wide + row[i + 1][1]];
  return row.toSpliced(i, 1);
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
