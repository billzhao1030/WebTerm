#!/usr/bin/env python3
"""README 里的图，存到 docs/images/。英文图里不能有中文，也不能有这台机器的信息，所以监控用的是演示数据。
    python3 tests/screenshots.py [en|zh]"""
import json
import math
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

import e2e

DOCS = Path(__file__).resolve().parent.parent / "docs/images"
TEXT = {
    "en": dict(
        demo="/tmp/demo", names=("Training", "Web API", "Data sync"), files=("data/test.csv", "data/train.csv", "notes/week-1.md"),
        prepare="train  48,000 images\\ntest    9,000 images", epoch="epoch", missing="No checkpoint named best.pt in results/",
        tests=("returns the prediction", "rejects a file that is too large", "answers within 50 ms"), passed="3 passed", listening="Listening on port 9000",
        commits=("Load data in parallel", "Add the evaluation script", "Tune the learning rate"), added="    warmup = 500  # steps\n",
        board=(("", False, "Meeting on Friday\n\nAsk about the new GPU server\nBring the loss curves"), ("Server", False, "Move the API to port 9100\n\ngit pull\npython3 serve.py --port 9100"), ("", False, "Papers to read\n\nRotary embeddings\nWarmup and batch size"),
               ("Training", True, "Next run\n\nWarm up for 500 steps, then compare with the last run.\n\npython3 train.py --warmup 500\npython3 evaluate.py --split test\n\nIf accuracy passes 95%, copy the checkpoint:\n\ncp results/best.pt models/v2.pt")), send="python3 train.py --w"),
    "zh": dict(
        demo="/tmp/demo-zh", names=("训练", "接口服务", "同步数据"), files=("data/测试集.csv", "data/训练集.csv", "notes/第1周.md"),
        prepare="训练集  48,000 张\\n测试集   9,000 张", epoch="第", missing="results/ 里没有 best.pt",
        tests=("能返回预测结果", "文件太大会拒绝", "50 毫秒内回答"), passed="3 项通过", listening="已在 9000 端口等待连接",
        commits=("并行读取数据", "加上评测脚本", "调整学习率"), added="    warmup = 500  # 步\n",
        board=(("", False, "周五组会\n\n问一下新的显卡服务器\n带上 loss 曲线"), ("服务器", False, "接口换到 9100 端口\n\ngit pull\npython3 serve.py --port 9100"), ("", False, "要读的论文\n\n旋转位置编码\n预热和批大小"),
               ("训练", True, "下一次训练\n\n先预热 500 步，再和上次比。\n\npython3 train.py --warmup 500\npython3 evaluate.py --split test\n\n准确率过了 95% 就留下来：\n\ncp results/best.pt models/v2.pt")), send="python3 train.py --w"),
}
TRAIN = '''import math
import time


def learning_rate(step, base=3e-4):
    """Warm up first, then follow a cosine."""
    return base * 0.5 * (1 + math.cos(math.pi * step / 10_000))


for epoch in range(1, 6):
    loss = 0.9 / epoch ** 0.8
    bar = "━" * epoch * 3 + "─" * (15 - epoch * 3)
    print(f"%s {epoch}/5  \\033[34m{bar}\\033[0m  loss \\033[33m{loss:.3f}\\033[0m  \\033[32m{99 - 24 * loss:.1f}%%\\033[0m", flush=True)
    time.sleep(0.2)
'''


def machine():
    """假的监控数据：一张忙着训练的显卡。"""
    rnd, now = random.Random(7), time.time()
    wave = lambda i, base, size, speed: base + size * math.sin(i / speed) + rnd.uniform(-size, size) / 2
    history = [{"ts": now - 600 + i * 5, "cpu": wave(i, 34, 9, 7), "mem": 41 + i / 40, "gpus": [[0 if i < 22 else min(100, wave(i, 93, 5, 3)), 4 if i < 20 else 71 + min(6, (i - 20) / 4)]],
                "down": max(0, wave(i, 9e6, 8e6, 9)), "up": max(0, wave(i, 1.6e6, 1e6, 6))} for i in range(121)]
    history[-1] |= {"cpu": 36, "gpus": [[95, 77]]}
    process = lambda pid, cpu, mb, label, command: {"pid": pid, "cpu": cpu, "mb": mb, "user": "me", "label": label, "command": command}
    return {
        "host": "gpu-server", "cpu": "AMD Ryzen 9 9950X", "ts": now, "cores": [max(3, min(100, rnd.gauss(34, 24))) for _ in range(32)], "load": [9.4, 8.8, 6.1], "uptime": 1_050_000,
        "memory": {"total": 65536, "used": 28900, "cached": 21400, "swap_total": 8192, "swap_used": 210},
        "gpus": [{"index": 0, "name": "NVIDIA GeForce RTX 4090", "util": 95, "used": 18900, "total": 24564, "mem": 77, "temp": 68, "power": 391, "limit": 450, "fan": 54}],
        "disks": [{"path": "/", "used": 820, "free": 980, "pct": 45.6}], "window": 600, "history": history,
        "top": [process(41822, 412, 9200, "python3 train.py", "python3 train.py"), process(41907, 88, 2100, "python3 sync.py", "python3 sync.py"),
                process(40211, 23, 640, "python3 serve.py", "python3 serve.py"), process(3120, 6, 410, "node", "node build.js"), process(988, 2, 96, "sshd", "sshd: me")],
        "gpu_processes": [{**process(41822, 0, 18700, "python3 train.py", "python3 train.py"), "kind": "C", "gpus": [0]}]}


def make(lang):
    say, demo, name = TEXT[lang], Path(TEXT[lang]["demo"]), lambda shot: shot if lang == "en" else f"{shot}.zh-CN"
    demo.mkdir()  # 已经有同名目录就停下，不动别人的东西
    r = None
    try:
        r = e2e.Run(DOCS, flags=("--force-device-scale-factor=2",))  # 模拟的双倍像素不行，终端只画出四分之一
        p = r.p
        for path, size in zip((*say["files"], "models/base.pt", "README.md"), (9000, 48000, 700, 2300000, 900)):
            (demo / path).parent.mkdir(exist_ok=True)
            (demo / path).write_text("x" * size)
        (demo / "train.py").write_text(TRAIN % say["epoch"])
        (demo / "prepare.py").write_text(f'print("{say["prepare"]}")\n')
        (demo / "evaluate.py").write_text(f'import sys\nsys.exit("{say["missing"]}")\n')
        (demo / "test_api.py").write_text("".join(f'print("\\033[32m✓\\033[0m {line}")\n' for line in say["tests"]) + f'print("\\033[1;32m{say["passed"]}\\033[0m")\n')
        (demo / "serve.py").write_text(f'''import time
print("{say["listening"]}", flush=True)
for path, ms in (("GET  /health", 1), ("POST /predict", 38), ("POST /predict", 41), ("POST /predict", 36)):
    print(f"\\033[32m200\\033[0m  {{path:<14}} {{ms:>3}} ms", flush=True)
time.sleep(600)
''')
        (demo / "sync.py").write_text("import time\ntime.sleep(600)\n")
        git = lambda *args: subprocess.run(["git", "-C", str(demo), "-c", "user.name=me", "-c", "user.email=me@example.com", *args], check=True, stdout=subprocess.DEVNULL)
        git("init", "-qb", "main")
        for line in say["commits"]:
            git("commit", "-q", "--allow-empty", "-m", line)

        data = json.dumps(machine())
        p.cdp("Page.enable")
        p.cdp("Page.addScriptToEvaluateOnNewDocument", source=f"""{{ const real = window.fetch, now = {data}, last = now.history.at(-1);
            const load = {{ cpu: last.cpu, mem: last.mem, gpu: last.gpus[0][0], vram: last.gpus[0][1], disk: 45, stopped: null }};
            window.fetch = (url, ...rest) => {{ const fake = String(url).startsWith('/api/monitor') ? (String(url).endsWith('since=0') ? now : {{ ...now, history: [] }}) : String(url).startsWith('/api/load') ? load : null;
              return fake ? Promise.resolve(new Response(JSON.stringify(fake), {{ headers: {{ 'Content-Type': 'application/json' }} }})) : real(url, ...rest); }}; }}""")
        size = lambda width, height, mobile=False: p.cdp("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=0, mobile=mobile)
        size(1360, 720)
        p.cdp("Page.navigate", url=f"http://webterm:{r.port}/static/icon.svg")  # 同一来源，但不会顺手开一个终端
        p.wait("location.host.startsWith('webterm')&&document.readyState==='complete'", "图标页")
        p.js(f"localStorage.setItem('prefs', JSON.stringify({{lang: '{lang}'}}))")
        r.open()

        def shot(title):
            time.sleep(1)
            if lang == "en":
                text = p.js("[...document.querySelectorAll('body *')].filter(n=>n.checkVisibility()).flatMap(n=>[...[...n.childNodes].filter(c=>c.nodeType===3).map(c=>c.data),n.placeholder,n.value]).filter(v=>typeof v==='string').join('\\n')")
                assert not (left := [line for line in text.splitlines() if any("\u3000" <= c <= "\u9fff" or "\uff00" <= c <= "\uffef" for c in line)]), f"英文图里还有中文：{left}"
            r.shot(name(title))

        def rename_nth(n):
            p.wait(f"webterm.views.size==={n + 1}", f"第 {n + 1} 个终端")
            old, new = r.ready(p.js(f"[...webterm.views.keys()][{n}]")), say["names"][n]
            p.js(f"fetch('/api/sessions/'+encodeURIComponent({json.dumps(old)}),{{method:'PATCH',body:JSON.stringify({{name:{json.dumps(new)}}})}}).then(()=>refreshSessions())")
            p.wait(f"!!{e2e.view(new)}", f"改名成 {new}")
            run(new, f"cd {demo}")
            p.js(f"{e2e.view(new)}.clear?.();true")
            return new

        def run(term, line, state="ok"):
            count = p.js(f"{e2e.view(term)}.cards.length")
            p.js(f"{e2e.view(term)}.run({json.dumps(line)});true")
            p.wait(f"{e2e.view(term)}.cards.length>{count}&&{e2e.last(term)}?.dataset.state==='{state}'", line)

        a = rename_nth(0)

        # 自己的 tmux 会话，Bubu 和 Dudu 的样子。先拍这张，这时候标签最少
        own = lambda *args: e2e.tmux(*args, sock=e2e.OUT)
        shell = "env PS1='$ ' bash --norc"
        own("new-session", "-d", "-s", "demo", "-n", "train", "-c", str(demo), "-x", "150", "-y", "40", shell)
        for option, value in (("mouse", "on"), ("status-right", "gpu-server %H:%M"), ("automatic-rename", "off")):
            own("set", "-g", option, value)
        for window in ("api", "logs"):
            own("new-window", "-d", "-t", "demo:", "-n", window, "-c", str(demo), shell)
        own("split-window", "-h", "-t", "demo:train", "-c", str(demo), shell)
        own("split-window", "-v", "-t", "demo:train.1", "-c", str(demo), shell)
        p.wait(f"!!{e2e.side('tmux:demo')}", "侧栏里有自己的 tmux 会话", 10)
        p.js("setPrefs({bar:'bubu',pet:'couple'});openSession('tmux:demo');true")
        p.wait(e2e.state_is("tmux:demo", "open"), "接上")
        time.sleep(1)
        for pane, line in enumerate(("clear; python3 train.py", "clear; git log --oneline --color | cat", "clear; python3 test_api.py")):
            own("send-keys", "-t", f"demo:train.{pane}", line, "Enter")
        own("select-pane", "-t", "demo:train.0")
        time.sleep(1.5)
        shot("tmux")
        p.js(f"{e2e.view('tmux:demo')}.panel.close();setPrefs({{bar:'plain',pet:'none'}});true")
        own("kill-session", "-t", "demo")
        p.wait(f"!{e2e.side('tmux:demo')}", "侧栏里没有了", 10)

        time.sleep(1.1)  # 侧栏按创建时间排，只精确到秒
        p.js("createSession();true")
        b = rename_nth(1)
        p.js("ACTIONS.columns();true")
        time.sleep(1.1)
        p.js(f"{e2e.view(b)}.panel.setActive();createSession();true")
        c = rename_nth(2)
        run(c, "python3 sync.py", "running")
        for line, state in (("python3 prepare.py", "ok"), ("python3 train.py", "ok"), ("python3 evaluate.py", "failed")):
            run(a, line, state)
        for line, state in (("git log --oneline --color", "ok"), ("python3 test_api.py", "ok"), ("python3 serve.py", "running")):
            run(b, line, state)
        p.js(f"{e2e.view(b)}.panel.setActive();{e2e.view(a)}.panel.setActive();setFiles(true);true")
        time.sleep(0.6)
        p.js("expandMore();true")
        shot("main")

        # 改文件
        r.click_node(demo / "train.py")
        p.click("#peek .edit")
        p.js("""(input=>{const at=input.value.indexOf('    return base');input.setSelectionRange(at,at)})(document.querySelector('#peek textarea'));true""")
        p.js(f"document.execCommand('insertText',false,{json.dumps(say['added'])});true")
        shot("edit")
        p.js("draft=null;hideFile();setFiles(false);true")
        time.sleep(0.6)

        # 监控和训练并排
        size(1680, 890)
        time.sleep(0.6)
        p.js(f"{e2e.view(b)}.panel.setActive();openMonitor();true")
        p.wait("document.querySelectorAll('.monitor tbody tr').length>=5", "监控")
        p.js(f"{e2e.view(a)}.panel.group.api.setSize({{width:440}});true")
        shot("monitor")
        p.js(f"panelOf(MONITOR).api.close();{e2e.view(a)}.panel.group.api.setSize({{width:560}});true")

        # 白板
        p.js(f"{json.dumps(say['board'])}.forEach(([folder,pinned,text],i)=>{{const n=addNote(text,folder);n.pinned=pinned;saveNote(n)}});true")
        p.wait("notes.size===4&&[...notes.values()].every(n=>n.rev&&!n.saving)", "白板存好")
        p.js(f"{e2e.view(b)}.panel.setActive();openNotes();true")
        p.wait("!!notesView?.note", "白板打开")
        p.js(f"(at=>notesView.input.setSelectionRange(at,at))(notesView.input.value.indexOf({json.dumps(say['send'])}));{e2e.view(a)}.panel.group.api.setSize({{width:370}});{e2e.view(b)}.panel.group.api.setSize({{width:400}});true")
        shot("notes")
        p.js("panelOf(NOTES).api.close();true")
        time.sleep(0.6)

        # 深色，常用命令
        size(1360, 720)
        time.sleep(0.6)
        p.js(f"""setPrefs({{theme:'dark'}});snippets=[];fetch('/api/snippets',{{method:'PUT',body:JSON.stringify({{items:[
            {{name:'',command:'nvidia-smi'}},{{name:'',command:'python3 train.py'}},{{name:'',command:'git log --oneline --color'}},{{name:'',command:'df -h /'}}]}})}});{e2e.view(b)}.panel.setActive();true""")
        time.sleep(0.5)
        p.js("ACTIONS.snippets();true")
        p.wait("document.querySelectorAll('#row-menu .snippet').length===4", "常用命令")
        shot("dark")
        p.js("closeRowMenu();setPrefs({theme:'light'});true")

        # 手机
        p.js(f"{e2e.view(a)}.panel.setActive();true")
        size(390, 760, True)
        r.open()
        r.ready(a)
        shot("phone")
    finally:
        if r:
            r.close()
        shutil.rmtree(demo)


for lang in sys.argv[1:] or TEXT:
    make(lang)
