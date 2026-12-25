'use strict';

// 把电脑上的文件拖进来就传到服务器。拖到终端上：传到它所在的文件夹，再把路径填进去；拖到文件栏上：传到那个文件夹。

const cwdOf = (view) => view && (view.cwd || sessions.find(({ name }) => name === view.name)?.cwd);

// 松手会传到哪：{ element, folder, view }
function dropTarget(target) {
  const node = target.closest?.('#files .node');
  const element = target.closest?.('.term, #files');
  if (!element) return null;
  if (element === files) {
    if (!place) return null;
    const path = node?.dataset.path;
    return { element, folder: !path ? place.root : node.classList.contains('dir') ? path : path.slice(0, path.lastIndexOf('/')) || '/' };
  }
  const view = panelsByName.get(element.dataset.session);
  const folder = cwdOf(view);
  return folder && { element, folder, view };
}

let dropping = null;
function showDrop(target) {
  if (dropping && dropping !== target?.element) delete dropping.dataset.drop;
  dropping = target?.element ?? null;
  if (target) target.element.dataset.drop = t`松手就传到 ${shortPath(target.folder)}`;
}

const hasFiles = ({ dataTransfer }) => dataTransfer?.types.includes('Files');
window.addEventListener('dragover', (event) => {
  if (!hasFiles(event)) return;
  event.preventDefault(); // 不拦的话，浏览器会离开这一页去打开那个文件
  event.stopPropagation();
  const target = dropTarget(event.target);
  event.dataTransfer.dropEffect = target ? 'copy' : 'none';
  showDrop(target);
}, true);
window.addEventListener('dragleave', (event) => { if (!event.relatedTarget) showDrop(null); }, true);
window.addEventListener('drop', (event) => {
  if (!hasFiles(event)) return;
  event.preventDefault();
  event.stopPropagation();
  const target = dropTarget(event.target);
  showDrop(null);
  if (!target) return;
  const items = [...event.dataTransfer.items].filter(({ kind }) => kind === 'file');
  const list = items.filter((item) => !item.webkitGetAsEntry?.()?.isDirectory).map((item) => item.getAsFile());
  if (list.length < items.length) toast(t`文件夹不能直接传，先打包成一个文件再拖`, { ms: 5000 });
  if (list.length) uploadAll(list, target);
}, true);

function send(file, folder, onprogress) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest(); // fetch 看不到传了多少
    request.open('POST', `/api/upload?${new URLSearchParams({ dir: folder, name: file.name })}`);
    request.setRequestHeader('Accept-Language', LANG);
    request.upload.onprogress = ({ loaded, total }) => onprogress(total ? loaded / total : 1);
    request.onload = () => request.status === 201 ? resolve(JSON.parse(request.response).path) : reject(new Error(request.response));
    request.onerror = () => reject(new Error(t`传到一半断了`));
    request.onabort = () => resolve(null);
    uploading = request;
    request.send(file);
  });
}

let uploading = null;
async function uploadAll(list, { folder, view }) {
  if (uploading) return toast(t`上一批还没传完，稍等`);
  const done = [];
  let stopped = false;
  try {
    for (const [i, file] of list.entries()) {
      const name = list.length > 1 ? `${file.name} (${i + 1}/${list.length})` : file.name;
      const show = (part) => toast(t`正在传 ${name} · ${Math.floor(part * 100)}%`, { button: t`取消`, ms: 1e9, onClick: () => { stopped = true; uploading?.abort(); } });
      show(0);
      const path = await send(file, folder, show);
      if (stopped) break;
      done.push(path);
    }
    toast(stopped ? t`已取消` : list.length > 1 ? t`${done.length} 个文件传到了 ${shortPath(folder)}` : t`${done[0].split('/').at(-1)} 传到了 ${shortPath(folder)}`, { ms: 4000 });
  } catch (error) {
    toastError(error);
  }
  uploading = null;
  loadFiles();
  // 一般的程序正在跑，别往它里面塞字
  if (view && done.length && view.mode !== 'stream' && view.state === 'open') insert(done, view);
}

// 手机上没法拖，点按钮选
function pickFiles() {
  const folder = place?.cwd;
  if (!folder) return;
  const input = el('input', { type: 'file', multiple: true, onchange: () => { if (input.files.length) uploadAll([...input.files], { folder }); } });
  input.click();
}
