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

// ---------- 画的：Bubu 和 Dudu ----------

// 每张图七个姿势并排：迈一步、再迈一步、站着、歪头、高兴、再高兴、睡着。每个姿势 120 高，width 是多宽
const DRAWN = {
  bear: { label: 'Bubu', width: 102 },
  panda: { label: 'Dudu', width: 102 },
  couple: { label: t`Bubu 和 Dudu`, width: 181 },
};

function drawnSheet(kind) {
  const height = 26;
  return { url: `/static/pets/${kind}.png`, width: DRAWN[kind].width * height / 120, height, count: 7, run: [0, 1], stand: [2, 2, 3, 3], hop: [4, 5], sleep: [6] };
}

const PETS = { ...DRAWN, ...PIXELS };
const sheets = new Map(); // 每种只画一次
function petSheet(kind) {
  if (!sheets.has(kind)) sheets.set(kind, DRAWN[kind] ? drawnSheet(kind) : pixelSheet(PIXELS[kind]));
  return sheets.get(kind);
}
