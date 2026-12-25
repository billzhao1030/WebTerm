'use strict';

// 在终端里搜索。卡片在网页上找，全部标出来；整屏的画面交给 tmux 找，它自己会翻到那里。都从最新的往上找。

const MATCHES_MAX = 2000;
const finder = {
  view: null, matches: [], at: 0, last: 'older',

  open(view = activeView()) {
    if (view?.find) return view.find(); // 白板有自己的搜索
    if (!view || view.state !== 'open') return;
    if (this.view !== view) this.close();
    this.view = view;
    view.element.append(this.bar);
    this.input.focus();
    this.input.select();
    if (this.input.value) this.search('new');
  },

  close() {
    const { view } = this;
    if (!view) return;
    this.view = null;
    this.bar.remove();
    this.mark([]);
    if (this.inTmux) this.ask(view, '', 'stop');
    this.inTmux = false;
    view.focus();
  },

  async ask(view, text, step) {
    try {
      const way = step === 'newer' ? 'newer' : 'older';
      const turn = step !== 'new' && way !== this.last;
      this.last = way;
      return (await api('POST', '/api/search', { session: view.name, text, step, turn })).count;
    } catch (error) {
      toastError(error);
      return 0;
    }
  },

  async search(step) {
    const { view } = this;
    const text = this.input.value;
    if (!view) return;
    if (['idle', 'stream'].includes(view.mode)) return this.searchCards(view, text, step);
    this.mark([]);
    this.inTmux = true;
    const count = await this.ask(view, text, text ? step : 'stop');
    if (view === this.view && text === this.input.value) this.count.textContent = !text ? '' : count ? t`${count} 处` : t`没找到`;
  },

  searchCards(view, text, step) {
    if (step === 'new' || this.matches.some((range) => !range.startContainer.isConnected)) {
      this.matches = text ? rangesIn(view.cards, text) : [];
      if (step === 'new') this.at = this.matches.length;
    }
    const total = this.matches.length;
    this.at = total ? (Math.min(this.at, total) + (step === 'newer' ? 1 : -1) + total) % total : 0;
    this.mark(this.matches, this.matches[this.at]);
    this.count.textContent = !text ? '' : total ? `${this.at + 1} / ${total}` : t`没找到`;
    this.matches[this.at]?.startContainer.parentElement.scrollIntoView({ block: 'center' });
  },

  mark(all, now) {
    if (!all.length) this.matches = [];
    if (!window.CSS?.highlights) return;
    CSS.highlights.set('found', new Highlight(...all));
    CSS.highlights.set('found-now', new Highlight(...(now ? [now] : [])));
  },
};

// 折叠着的卡片里有，就先展开
function rangesIn(cards, text) {
  const wanted = text.toLowerCase();
  const found = [];
  for (const card of cards) {
    if (card.text?.toLowerCase().includes(wanted)) card.output.querySelector('.fold')?.click();
    for (const line of card.element.querySelectorAll('.command, .line')) {
      const whole = line.textContent.toLowerCase();
      if (whole.length !== line.textContent.length) continue; // 极少数字母变小写会变长，位置就对不上了
      for (let at = whole.indexOf(wanted); at >= 0; at = whole.indexOf(wanted, at + wanted.length)) {
        found.push(rangeOf(line, at, at + wanted.length));
      }
    }
  }
  return found.slice(-MATCHES_MAX);
}

function rangeOf(line, start, end) {
  const range = document.createRange();
  const walker = document.createTreeWalker(line, NodeFilter.SHOW_TEXT);
  let before = 0;
  for (let node; (node = walker.nextNode()); before += node.length) {
    if (start >= before && start < before + node.length) range.setStart(node, start - before);
    if (end <= before + node.length) { range.setEnd(node, end - before); break; }
  }
  return range;
}

{
  let timer;
  finder.input = el('input', { type: 'text', placeholder: t`搜索输出`, spellcheck: false, autocapitalize: 'off', oninput: () => { clearTimeout(timer); timer = setTimeout(() => finder.search('new'), 200); } });
  finder.count = el('span', { className: 'count' });
  const button = (name, title, onclick) => el('button', { title, onclick }, icon(name));
  finder.bar = el('div', { className: 'find' }, finder.input, finder.count,
    button('up', t`往上找 Enter`, () => finder.search('older')), button('down', t`往下找 Shift+Enter`, () => finder.search('newer')),
    button('close', t`关闭 Esc`, () => finder.close()));
  finder.bar.onkeydown = (event) => {
    if (event.isComposing || event.keyCode === 229) return;
    if (event.key === 'Escape') finder.close();
    else if (event.key === 'Enter' && event.target === finder.input) finder.search(event.shiftKey ? 'newer' : 'older');
    else return;
    event.preventDefault();
    event.stopPropagation();
  };
}
