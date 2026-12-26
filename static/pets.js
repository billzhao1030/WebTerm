'use strict';

// 在 tmux 状态栏上跑的小动物。每种最后都变成一长条图：几个姿势并排，用的时候挪着看。

// ---------- 像素的 ----------

// 一个字符一个像素，点是透明的，脸朝右。body 是上面 10 行，legs 是底下 2 行：迈一步、再迈一步、站着；sleep 是睡着的整张。
const PIXELS = {
  cat: {
    label: t`小猫`, colors: { k: '#4a3228', o: '#f6a04d', d: '#dd7f2e', w: '#fff4e3', p: '#ff9db0', e: '#2b1d18' },
    body: [
      '..........k.....k.',
      '.........kok...kok',
      '.kk......kpokkkopk',
      'kook.....koodododk',
      'kok......kooeooeok',
      'kok.kkkkkkopowwopk',
      'kookodododkowkkwok',
      '.kooooooookkwwwkk.',
      '..koooooooookkk...',
      '..kooowwwwoook....',
    ],
    legs: [['..kokkkkkkkkok....', '..kk........kk....'], ['...kokk..kkok.....', '....kk....kk......'], ['..kokok..kokok....', '..kkkkk..kkkkk....']],
    sleep: [
      '..................',
      '..................',
      '..................',
      '..................',
      '..........k.....k.',
      '.........kok...kok',
      '...kkkkkkkpokkkopk',
      '.kkoooooookododook',
      'koodododokokkokkok',
      'kooooooookopowwopk',
      'kokkkooookkowkkwok',
      '.kkkkkkkkkkkkkkkk.',
    ],
  },
  shiba: {
    label: t`柴犬`, colors: { k: '#4b2f22', o: '#e9924a', d: '#cf7434', w: '#fff6ea', p: '#ff9db0', e: '#22160f' },
    body: [
      '.........kk....kk.',
      '.........kokkkkok.',
      '.kkk.....koooooook',
      'kowok....kowoowook',
      'kowwk....kooeooeok',
      'kook.kkkkkwwowwwwk',
      '.kokkoooookwwkkwwk',
      '..koooooooowwwwwk.',
      '..koooooowwkkkkk..',
      '..koowwwwwwwok....',
    ],
    legs: [['..kokkkkkkkkok....', '..kk........kk....'], ['...kokk..kkok.....', '....kk....kk......'], ['..kokok..kokok....', '..kwkwk..kwkwk....']],
    sleep: [
      '..................',
      '..................',
      '..................',
      '..................',
      '.........kk....kk.',
      '.........kokkkkok.',
      '...kkkkkkkoooooook',
      '.kkooooookowoowook',
      'kwwkoooookokkokkok',
      'kwwwkooookwwwkkwwk',
      'koowwkwwwkkwwwwwk.',
      '.kkkkkkkkkkkkkkk..',
    ],
  },
  duck: {
    label: t`小鸭`, colors: { k: '#6b4a12', o: '#ffd84a', d: '#f2b92c', w: '#fff3b8', p: '#ff9db0', e: '#2b1d08', b: '#ff8a2b' },
    body: [
      '..........kkkk....',
      '.........koooook..',
      '.........kooeook..',
      '.........koooobbbk',
      'k........koopbbbk.',
      'kkk......koookkk..',
      'kookkkkkkoook.....',
      'koooddddooook.....',
      '.kooodddooook.....',
      '..kkoooooookk.....',
    ],
    legs: [['...kkkkkkkk.......', '...bb...bb........'], ['....kkkkkk........', '.....bbbb.........'], ['....kkkkkkk.......', '....bbb.bbb.......']],
    sleep: [
      '..................',
      '..................',
      '..................',
      '..................',
      '.........kkkk.....',
      '........koooook...',
      '........kokkook...',
      'kkk.kkkkkooobbbk..',
      'kookoddddoopbbk...',
      '.koooddddoookk....',
      '.koooooooooook....',
      '..kkkkkkkkkkk.....',
    ],
  },
  dino: {
    label: t`小恐龙`, colors: { k: '#1f4a35', o: '#63c27a', d: '#3f9e5c', w: '#e9f9d8', p: '#ff9db0', e: '#12281d' },
    body: [
      '.........kkkkkkk..',
      '........kooooooook',
      '.......dkoeooooook',
      '........koooooooko',
      '.......dkopowwwwwk',
      'k.......koookkkkk.',
      'kk....dkkoowk.....',
      'kok.dkkoooowkk....',
      'kookkooooowwkok...',
      '.koooooooowwk.....',
    ],
    legs: [['..kkooookkook.....', '...kkk....kkk.....'], ['..kkkoookkok......', '....kkk..kk.......'], ['..kkookkkook......', '....kkk..kkk......']],
    sleep: [
      '..................',
      '..................',
      '..................',
      '..................',
      '..................',
      '...d.d.d..........',
      '...kkkkkk.kkkkkkk.',
      '.kkooooookoooooook',
      'kooooooookokkooook',
      'kooooooookopoooook',
      'koooowwwwkkwwwwwkk',
      '.kkkkkkkkkkkkkkkk.',
    ],
  },
};

function pixelSheet({ body, legs, sleep, colors }) {
  const frames = [...legs.map((pair) => [...body, ...pair]), sleep];
  const [width, height] = [body[0].length, sleep.length];
  const canvas = el('canvas', { width: width * frames.length, height });
  const paint = canvas.getContext('2d');
  frames.forEach((rows, frame) => rows.forEach((row, y) => [...row].forEach((dot, x) => {
    if (dot === '.') return;
    paint.fillStyle = colors[dot];
    paint.fillRect(frame * width + x, y, 1, 1);
  })));
  return { url: canvas.toDataURL(), width: width * 2, height: height * 2, count: frames.length, pixelated: true, run: [0, 1], hop: [0, 1], stand: [2], sleep: [3] };
}

// ---------- 画的：小熊、熊猫，还有它们俩牵着手 ----------

const LINE = '#4b2622';
const FURS = {
  bear: { fur: '#dba88c', ear: '#8d5b49', paw: '#dba88c', cheek: '#fbc878' },
  panda: { fur: '#fff', ear: LINE, paw: LINE, cheek: '#ffb6b3' },
};

// 胳膊和腿：[横, 竖, 转多少度]。横是离身子中线多远
const POSES = {
  walkA: { tilt: -3, legs: [[-8.5, 50, 28], [7, 47.5, -34]], arms: [[-14, 38, 44], [14, 36, -66]], look: 'open' },
  walkB: { tilt: 3, legs: [[-7, 47.5, 34], [8.5, 50, -28]], arms: [[-14, 36, 66], [14, 38, -44]], look: 'open' },
  stand: { tilt: 0, legs: [[-6, 50.5, 0], [6, 50.5, 0]], arms: [[-13, 39, 24], [13, 39, -24]], look: 'smile' },
  wave: { tilt: 4, legs: [[-6, 50.5, 0], [6, 50.5, 0]], arms: [[-13, 39, 24], [21.5, 30, -140]], look: 'open' },
  hop: { tilt: 0, legs: [[-8, 49, 28], [8, 49, -28]], arms: [[-21, 31, 135], [21, 31, -135]], look: 'happy' },
  sleep: {},
};

function petFeatures(look, cheek, y) {
  const eyes = {
    happy: `<path d="M-13 ${y + 1}q2.6-3.6 5.2 0M9 ${y + 1}q2.6-3.6 5.2 0" fill="none"/>`,
    asleep: `<path d="M-13.4 ${y}q2.8 2.8 5.6 0M8.6 ${y}q2.8 2.8 5.6 0" fill="none"/>`,
  }[look] ?? `<g fill="${LINE}" stroke="none"><circle cx="-10" cy="${y}" r="2.5"/><circle cx="11.6" cy="${y}" r="2.5"/></g>`;
  const tongue = look === 'open' || look === 'happy' ? `<path d="M-1.6 ${y + 2.6}v1.6a2.5 2.9 0 0 0 5 0v-1.6" fill="#ff8f93" stroke-width="1.5"/>` : '';
  return `<g fill="${cheek}" stroke="none"><circle cx="-16" cy="${y + 5.5}" r="4.6"/><circle cx="17.4" cy="${y + 5.5}" r="4.6"/></g>${eyes}${tongue}<path d="M-3 ${y + 1.2}q1.9 2.6 3.8.3q1.9 2.3 3.8-.3" fill="none" stroke-width="1.7"/>`;
}

// x 是站在哪，hold 是牵着、不用画出来的那只手
function drawPet(kind, pose, x, hold) {
  const { fur, ear, paw, cheek } = FURS[kind];
  const ears = (y, r) => `<g fill="${ear}"><circle cx="-16.5" cy="${y}" r="${r}"/><circle cx="16.5" cy="${y}" r="${r}"/></g>`;
  const at = (inside) => `<g transform="translate(${x} 0)">${inside}</g>`;
  if (pose === 'sleep') return at(`<path d="M-25 54c-3-9 4-17 14-17h24c8 0 13 8 11 17z" fill="${fur}"/>${ears(25, 6)}<rect x="-22" y="21" width="47" height="33" rx="17" fill="${fur}"/>${petFeatures('asleep', cheek, 38)}`);
  const { tilt, legs, arms, look } = POSES[pose];
  const limb = ([lx, ly, turn], color, long) => `<ellipse cx="${lx}" cy="${ly}" rx="4.3" ry="${long}" transform="rotate(${turn} ${lx} ${ly})" fill="${color}"/>`;
  return at(`${legs.map((leg) => limb(leg, paw, 5.4)).join('')}${arms.filter((_, i) => i !== hold).map((arm) => limb(arm, fur, 6.2)).join('')}
    <path d="M-12 34h24c1.6 5 1.6 10-1 13-4 3.2-18 3.2-22 0-2.6-3-2.6-8-1-13z" fill="${fur}"/>
    <g transform="rotate(${tilt} 0 38)">${ears(8.2, 6.2)}<rect x="-24" y="3.5" width="48" height="34.5" rx="17.2" fill="${fur}"/>${petFeatures(look, cheek, 21.5)}</g>`);
}

const drawHeart = (x, y, size) => `<path transform="translate(${x} ${y}) scale(${size})" d="M0 3C-3.5-1.5-1-4 0-1.6 1-4 3.5-1.5 0 3z" fill="#ff6f86" stroke="none"/>`;
const other = { walkA: 'walkB', walkB: 'walkA' };
const DRAWN = {
  bear: { label: t`小熊`, width: 58, draw: (pose) => drawPet('bear', pose, 29) },
  panda: { label: t`熊猫`, width: 58, draw: (pose) => drawPet('panda', pose, 29) },
  couple: { label: t`小熊和熊猫`, width: 108, draw: (pose) => {
    if (pose === 'sleep') return drawPet('bear', pose, 30) + drawPet('panda', pose, 77) + drawHeart(53, 13, 1.7);
    const held = pose !== 'wave';
    return drawPet('bear', pose, 30, held ? 1 : null) + drawPet('panda', other[pose] ?? pose, 78, held ? 0 : null) + (pose === 'hop' ? drawHeart(54, 8, 2) : '');
  } },
};

function drawnSheet({ width, draw }) {
  const poses = Object.keys(POSES);
  const all = width * poses.length;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${all}" height="57" viewBox="0 0 ${all} 57"><g stroke="${LINE}" stroke-width="2.3" stroke-linejoin="round" stroke-linecap="round">${poses.map((pose, i) => `<g transform="translate(${i * width} 0)">${draw(pose)}</g>`).join('')}</g></svg>`;
  const height = 26;
  const sheet = { url: `data:image/svg+xml,${encodeURIComponent(svg)}`, width: Math.round(width / 57 * height), height, count: poses.length, run: [0, 1], stand: [2, 2, 3, 3], hop: [4], sleep: [5] };
  // 直接用矢量图的话，每走一步浏览器都要重画一遍。先画成位图，顺便描一圈白边，深色底上也看得清手脚
  const image = new Image();
  image.src = sheet.url;
  sheet.ready = image.decode().then(() => {
    const canvas = el('canvas', { width: all * 2, height: 114 });
    const paint = canvas.getContext('2d');
    Object.assign(paint, { shadowColor: '#fff', shadowBlur: 3 });
    for (let i = 0; i < 2; i++) paint.drawImage(image, 0, 0, canvas.width, canvas.height);
    sheet.url = canvas.toDataURL();
  }, () => {});
  return sheet;
}

const PETS = { ...DRAWN, ...PIXELS };
const sheets = new Map(); // 每种只画一次
function petSheet(kind) {
  if (!sheets.has(kind)) sheets.set(kind, DRAWN[kind] ? drawnSheet(DRAWN[kind]) : pixelSheet(PIXELS[kind]));
  return sheets.get(kind);
}
