#!/usr/bin/env python3
"""用真的无头 Chrome 走一遍 webterm：鼠标、键盘、中文输入法、拖拽、剪贴板都是真事件。

    python3 tests/e2e.py [--shots 目录]

自己起一个临时服务、两份私有 tmux（tmux -L）和一个临时 HOME，碰不到真实的终端和命令历史。
页面用 http://webterm:<端口>/ 打开而不是 127.0.0.1：浏览器把 127.0.0.1 当安全来源，
会放开完整剪贴板接口，那样就测不出「http + Tailscale IP」下复制到底行不行。
"""
import argparse, base64, json, os, re, shutil, signal, socket, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

import websocket

ROOT = Path(__file__).resolve().parents[1]
SOCK = f"webterm-e2e-{os.getpid()}"
OUT = SOCK + "-out"  # 扮演用户自己平时用的那份 tmux
KEYS = {"Enter": (13, "\r"), "Escape": (27, ""), "Backspace": (8, ""), "Tab": (9, ""), "F2": (113, ""), "ArrowUp": (38, ""), "ArrowDown": (40, ""), "Delete": (46, "")}
ALT, CTRL, SHIFT = 1, 2, 8


GROUPS = {"cards": range(1, 6), "windows": (6, 7, 8, 9, 16), "life": range(10, 15), "app": (15, 17, 18, 19), "files": (20, 21, 22), "edit": (28, 29), "extras": (30, 31, 32), "monitor": (33, 34), "tools": (35, 36, 37), "reboot": (38,), "login": (39,), "notes": (40, 41), "panes": (42, 43, 44), "skins": (45,), "english": (23,), "find": (24, 25), "news": (26,), "phone": (27,)}  # 组内有先后，组间互不相干，并行跑


class Page:
    def __init__(self, url):
        self.ws = websocket.create_connection(url, timeout=20, suppress_origin=True)
        self.n, self.events = 0, []
        for d in ("Page", "Runtime", "Log"):
            self.cdp(f"{d}.enable")

    def cdp(self, method, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get("id") == self.n:
                if "error" in m:
                    raise RuntimeError(f"{method}: {m['error']}")
                return m["result"]
            self.events.append(m)

    def js(self, expr):
        r = self.cdp("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in r:
            raise RuntimeError(f"{expr}: {r['exceptionDetails']['exception'].get('description')}")
        return r["result"].get("value")

    def wait(self, expr, what, timeout=8):
        end = time.time() + timeout
        while time.time() < end:
            v = self.js(expr)
            if v:
                return v
            time.sleep(0.03)
        raise AssertionError(f"等不到：{what}")

    def mouse(self, kind, x, y, **kw):
        self.cdp("Input.dispatchMouseEvent", type=kind, x=x, y=y, **kw)

    def click(self, sel):
        self.wait(f"(e=>e&&e.getClientRects().length>0)(document.querySelector({json.dumps(sel)}))", sel)
        x, y = self.center(sel)
        self.mouse("mouseMoved", x, y)
        self.mouse("mousePressed", x, y, button="left", buttons=1, clickCount=1)
        self.mouse("mouseReleased", x, y, button="left", clickCount=1)

    def rect(self, sel):
        return self.js(f"(r=>[r.x,r.y,r.width,r.height])(document.querySelector({json.dumps(sel)}).getBoundingClientRect())")

    def center(self, sel):
        x, y, w, h = self.rect(sel)
        return x + w / 2, y + h / 2

    def text(self, s):
        for c in s:
            self.cdp("Input.dispatchKeyEvent", type="keyDown", key=c, text=c, unmodifiedText=c)
            self.cdp("Input.dispatchKeyEvent", type="keyUp", key=c)

    def key(self, k, mods=0, commands=()):
        code, txt = KEYS[k] if k in KEYS else (ord(k.upper()), "")
        kw = dict(key=k, code=k if k in KEYS else f"Key{k.upper()}", windowsVirtualKeyCode=code, modifiers=mods)
        self.cdp("Input.dispatchKeyEvent", type="keyDown" if txt else "rawKeyDown", text=txt, commands=list(commands), **kw)
        self.cdp("Input.dispatchKeyEvent", type="keyUp", **kw)

    def drag(self, x0, y0, x1, y1):
        """HTML5 拖放由 CDP 截下来再逐步投递；不是 HTML5 拖放（比如终端里选字）就是普通的按住移动。"""
        self.cdp("Input.setInterceptDrags", enabled=True)
        seen = len(self.events)
        self.mouse("mouseMoved", x0, y0)
        self.mouse("mousePressed", x0, y0, button="left", buttons=1, clickCount=1)
        for i in range(1, 9):
            self.mouse("mouseMoved", x0 + (x1 - x0) * i / 8, y0 + (y1 - y0) * i / 8, button="left", buttons=1)
            time.sleep(0.03)
        data = next((e["params"]["data"] for e in self.events[seen:] if e["method"] == "Input.dragIntercepted"), None)
        if data:
            for kind in ("dragEnter", "dragOver", "dragOver", "drop"):
                self.cdp("Input.dispatchDragEvent", type=kind, x=x1, y=y1, data=data)
                time.sleep(0.12)
        self.mouse("mouseReleased", x1, y1, button="left", clickCount=1)
        self.cdp("Input.setInterceptDrags", enabled=False)


def tmux(*a, sock=SOCK):
    return subprocess.run(["tmux", "-L", sock, *a], capture_output=True, text=True).stdout


def sessions():
    return set(tmux("list-sessions", "-F", "#{session_name}").split())


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def term(name):
    return f'.term[data-session="{name}"]'


def state_is(name, st):
    return f"document.querySelector({json.dumps(term(name))})?.dataset.state==={json.dumps(st)}"


def screen(name):
    return (f"(t=>{{let b=t.buffer.active,o=[];for(let i=0;i<t.rows;i++)o.push(b.getLine(b.viewportY+i)?.translateToString(true)??'');"
            f"return o.join('\\n')}})(window.webterm.terms.get({json.dumps(name)}))")


def shows(name, s):
    return f"window.webterm.terms.has({json.dumps(name)})&&{screen(name)}.includes({json.dumps(s)})"


def view(name):
    return f"window.webterm.views.get({json.dumps(name)})"


def last(name):
    return f"{view(name)}?.cards.at(-1)?.element"


def side(name):
    return "document.querySelector(" + json.dumps(f'#sessions [data-session="{name}"]') + ")"


def mode_is(name, mode):
    return f"document.querySelector({json.dumps(term(name))})?.dataset.mode==={json.dumps(mode)}"


class Run:
    def __init__(self, shots, flags=()):
        self.tmp = Path(tempfile.mkdtemp(prefix="webterm-e2e-"))
        self.port, self.shots, self.srv, self.fails = free_port(), shots, None, []
        self.home = self.tmp / "home"
        self.home.mkdir()
        os.environ.pop("XDG_DATA_HOME", None)  # 回收站跟着 HOME 走
        os.environ["HOME"] = str(self.home)  # 之后起的每个进程都算在内：不带配置的 bash 退出时会把 ~/.bash_history 截到 500 行
        (self.home / ".bashrc").write_text("HISTCONTROL=ignoreboth\nPS1='\\w\\$ '\nalias ll='ls -la'\n")
        (self.home / ".profile").write_text(". ~/.bashrc\n")
        (self.home / ".bash_history").write_text("echo oldest\ngit status\necho newest\n")
        (self.home / "项目 文件夹").mkdir()
        (self.home / "notes.txt").write_text("笔记\n")
        subprocess.run(["git", "init", "-qb", "main", str(self.home / "repo")], check=True)
        self.start_server()
        self.chrome = subprocess.Popen(
            ["google-chrome", "--headless=new", f"--user-data-dir={self.tmp / 'chrome'}", "--remote-debugging-port=0",
             "--host-resolver-rules=MAP webterm 127.0.0.1", "--password-store=basic", "--no-first-run",
             "--no-default-browser-check", "--disable-extensions", "--accept-lang=zh-CN", "--window-size=1440,900", *flags, "about:blank"],
            env={**os.environ, "TMPDIR": str(self.tmp)}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        f = self.tmp / "chrome/DevToolsActivePort"
        end = time.time() + 15
        while not (f.exists() and f.read_text().strip()):
            assert time.time() < end, "Chrome 没起来"
            time.sleep(0.05)
        dev = f.read_text().split()[0]
        tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{dev}/json"))
        self.p = Page(next(t for t in tabs if t["type"] == "page")["webSocketDebuggerUrl"])
        self.p.cdp("Emulation.setFocusEmulationEnabled", enabled=True)

    def start_server(self):
        self.srv = subprocess.Popen(
            [sys.executable, str(ROOT / "server.py"), "--port", str(self.port), "--tmux-socket", SOCK, "--outside-socket", OUT,
             "--state-dir", str(self.tmp / "state")], env={**os.environ, "HOME": str(self.home)}, cwd=self.home, stdout=open(self.tmp / "server.log", "a"), stderr=subprocess.STDOUT)
        end = time.time() + 8
        while True:
            try:
                return socket.create_connection(("127.0.0.1", self.port), 0.2).close()
            except OSError:
                assert time.time() < end and self.srv.poll() is None, (self.tmp / "server.log").read_text()
                time.sleep(0.05)

    def stop_server(self):
        self.srv.terminate()
        self.srv.wait(8)

    def open(self):
        self.p.cdp("Page.navigate", url=f"http://webterm:{self.port}/")
        self.p.wait("location.host.startsWith('webterm')&&document.readyState==='complete'&&!!window.webterm", "页面加载")

    def close(self):
        for fn in (lambda: os.killpg(self.chrome.pid, signal.SIGTERM), lambda: self.chrome.wait(8), self.stop_server):
            try:
                fn()
            except (OSError, subprocess.TimeoutExpired):
                pass
        for sock in (SOCK, OUT):
            tmux("kill-server", sock=sock)
            Path(f"/tmp/tmux-{os.getuid()}/{sock}").unlink(missing_ok=True)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def shot(self, name):
        if self.shots:
            self.shots.mkdir(parents=True, exist_ok=True)
            (self.shots / f"{name}.png").write_bytes(base64.b64decode(self.p.cdp("Page.captureScreenshot")["data"]))

    def new(self):
        before = sessions()
        self.p.click("#new")
        end = time.time() + 8
        while not (added := sessions() - before):
            assert time.time() < end, "点了新建，没有新终端"
            time.sleep(0.03)
        return self.ready(added.pop())

    def ready(self, name):
        self.p.wait(state_is(name, "open"), f"{name} 连上")
        self.p.wait(mode_is(name, "idle") + f"&&{view(name)}.live&&{view(name)}.phase==='typing'", f"{name} 可以输入")
        return name

    def type(self, name, line):
        self.p.click(term(name) + " .composer textarea")
        self.p.text(line)
        self.p.key("Enter")

    def cmd(self, name, line, expect, state="ok"):
        """在输入框里打一条命令，等它的卡片结束，输出要正好是 expect（None 不管）。"""
        n = self.p.js(f"{view(name)}.cards.length")
        self.type(name, line)
        self.p.wait(f"{view(name)}.cards.length>{n}&&{last(name)}?.dataset.state!=='running'", f"「{line}」跑完")
        time.sleep(0.08)
        got = self.p.js(f"{last(name)}.querySelector('.output').innerText")
        if expect is not None:
            assert got.strip() == expect, f"「{line}」的输出是 {got!r}"
        now = self.p.js(f"{last(name)}.dataset.state")
        assert now == state, f"「{line}」的状态是 {now}"
        title = self.p.js(f"{last(name)}.querySelector('.command').textContent")
        assert title == line, f"卡片上的命令是 {title!r}，打的是 {line!r}"
        return got

    def focused_input(self, name):
        return self.p.js(f"document.activeElement==={view(name)}.composer.input")

    def value(self, name):
        return self.p.js(f"{view(name)}.composer.input.value")

    def clear_input(self, name):
        self.p.js(f"{view(name)}.composer.set('')")

    def close_tab(self, name):
        x, y = self.p.js(f"(r=>[r.x+r.width/2,r.y+r.height/2])(window.webterm.dock().panels.find(p=>p.view.content==={view(name)})"
                         f".view.tab.element.querySelector('button').getBoundingClientRect())")
        self.p.mouse("mouseMoved", x, y)
        self.p.mouse("mousePressed", x, y, button="left", buttons=1, clickCount=1)
        self.p.mouse("mouseReleased", x, y, button="left", clickCount=1)

    def until(self, check, what, timeout=8):
        end = time.time() + timeout
        while not check():
            assert time.time() < end, f"等不到：{what}"
            time.sleep(0.05)

    # ---- 场景，按顺序跑，后面的接着前面的状态 ----

    def t01_first_visit_and_cards(self):
        assert self.p.js("isSecureContext") is False, "这个来源不该是安全上下文，否则剪贴板测了等于没测"
        assert self.focused_input(self.a), "打开就该能直接打字"
        self.cmd(self.a, "echo hi-$((6*7))", "hi-42")
        self.cmd(self.a, "ls /nope-xyz", None, "failed")
        assert "退出码 2" in self.p.js(f"{last(self.a)}.querySelector('.meta').textContent")
        self.cmd(self.a, "printf '\\e[31m红\\e[0m 1%%\\r\\e[31m红\\e[0m 99%%\\n'", "红 99%")
        self.cmd(self.a, "echo hi-$((6*7))", "hi-42")
        self.cmd(self.a, "echo hi-$((6*7))", "hi-42")  # 重复的命令历史里不记，名字要从回显里读
        self.type(self.a, " echo secret")
        self.p.wait(f"{last(self.a)}.querySelector('.command').textContent==='echo secret'", "空格开头的命令不进历史，也要显示对")
        assert "secret" not in (self.home / ".bash_history").read_text()
        self.cmd(self.a, "seq 200", None)
        assert self.p.js(f"{last(self.a)}.querySelectorAll('.line').length") == 24, "长输出没折叠"
        self.p.js(f"{last(self.a)}.querySelector('.fold').click()")
        assert self.p.js(f"{last(self.a)}.querySelectorAll('.line').length") == 200, "展开后行数不对"
        self.p.js(f"{view(self.a)}.deck.scrollTop=0")
        time.sleep(0.1)
        self.cmd(self.a, "echo bottom", "bottom")
        assert self.p.js(f"{view(self.a)}.atEnd()"), "运行命令后要回到最底下"

    def t02_chinese_ime_and_multiline(self):
        self.p.click(term(self.a) + " .composer textarea")
        self.p.text("echo ")
        self.p.cdp("Input.imeSetComposition", text="ni hao", selectionStart=6, selectionEnd=6)
        self.p.cdp("Input.insertText", text="你好终端")
        assert self.value(self.a) == "echo 你好终端", self.value(self.a)
        self.p.key("Enter")
        self.p.wait(f"{last(self.a)}.querySelector('.output').innerText.trim()==='你好终端'", "中文输出")
        self.p.js(f"{view(self.a)}.composer.set('for i in 一 二; do\\n\\techo $i\\ndone')")
        self.p.key("Enter")
        self.p.wait(f"{last(self.a)}.querySelector('.output').innerText.trim()==='一\\n二'", "多行命令")

    def t03_history_and_completion(self):
        self.p.click(term(self.a) + " .composer textarea")
        self.p.text("git")
        self.p.key("ArrowUp")
        self.until(lambda: self.value(self.a) == "git status", "↑ 找到以 git 开头的历史")
        self.p.key("ArrowDown")
        self.until(lambda: self.value(self.a) == "git", "↓ 回到原来打的字")
        self.clear_input(self.a)
        self.p.text("cat no")
        self.p.key("Tab")
        self.until(lambda: self.value(self.a) == "cat notes.txt ", "Tab 补全文件名")
        self.clear_input(self.a)
        self.p.text("cd 项")
        self.p.key("Tab")
        self.until(lambda: self.value(self.a) == "cd 项目\\ 文件夹/", "Tab 补全带空格的中文目录")
        self.p.key("Enter")
        self.p.wait(f"{view(self.a)}.composer.place.textContent.endsWith('项目 文件夹')", "换目录后显示新目录")
        self.p.wait(f"{view(self.a)}.panel.title==='项目 文件夹'", "标签页显示目录名")
        self.cmd(self.a, "cd ~/repo", "")
        self.p.wait(f"{view(self.a)}.composer.branch.textContent==='main'", "显示 git 分支")
        self.p.text("sl")
        self.p.key("Tab")
        self.p.wait(f"{view(self.a)}.composer.list.hidden===false||{view(self.a)}.composer.input.value.startsWith('sleep')", "命令补全")
        self.shot("suggest")
        self.p.key("Escape")
        self.clear_input(self.a)

    def t04_running_program_gets_keys(self):
        self.type(self.a, "read -p 'name? ' x; echo got=$x; sleep 30")
        self.p.wait(mode_is(self.a, "stream"), "切到运行中")
        self.p.wait(f"{last(self.a)}.innerText.includes('name?')", "看得到程序的提问")
        self.p.text("abc")
        self.p.key("Enter")
        self.p.wait(f"{last(self.a)}.innerText.includes('got=abc')", "按键送到程序里")
        self.shot("running")
        self.p.key("c", CTRL)
        self.p.wait(mode_is(self.a, "idle"), "Ctrl+C 停下")
        assert self.p.js(f"{last(self.a)}.dataset.state") == "stopped"
        time.sleep(0.1)
        assert self.focused_input(self.a), "停下以后焦点要回到输入框"

    def t05_fullscreen_program(self):
        self.type(self.a, "nano notes2.txt")
        self.p.wait(mode_is(self.a, "full"), "nano 切到全屏")
        self.p.text("hello-nano")
        self.p.wait(shows(self.a, "hello-nano"), "nano 里能打字")
        self.shot("nano")
        self.p.key("o", CTRL)
        self.p.key("Enter")
        self.p.key("x", CTRL)
        self.p.wait(mode_is(self.a, "idle"), "退出 nano 回到卡片")
        self.cmd(self.a, "cat notes2.txt", "hello-nano")

    def t06_drag_tab_to_split(self):
        self.cmd(self.a, "cd ~/repo", "")
        self.b = self.new()
        assert self.p.js(f"{view(self.b)}.cwd").endswith("/repo"), "新终端没有开在当前目录"
        tab = self.p.js(f"(r=>[r.x+r.width/3,r.y+r.height/2])(window.webterm.dock().getPanel('cards:{self.b}').view.tab.element.getBoundingClientRect())")
        x, y, w, h = self.p.rect(term(self.b))
        self.p.drag(*tab, x + w * 0.93, y + h / 2)
        self.p.wait(f"[{json.dumps(term(self.a))},{json.dumps(term(self.b))}].every(s=>{{let e=document.querySelector(s);"
                    "return e&&e.getBoundingClientRect().width>200})", "左右两个终端同时可见")
        ra, rb = self.p.rect(term(self.a)), self.p.rect(term(self.b))
        assert ra[0] + ra[2] <= rb[0] + 2, f"没有左右分开：{ra} {rb}"
        time.sleep(0.4)
        cols = self.p.js(f"{view(self.b)}.term.cols")
        self.cmd(self.b, "tput cols", str(cols))
        self.cmd(self.b, "printf 'x%.0s' $(seq $(tput cols))", None)
        assert self.p.js(f"(l=>l.scrollWidth<=l.clientWidth&&l.getBoundingClientRect().height<40)({last(self.b)}.querySelector('.line'))"), "程序以为放得下的一行，卡片里折行了"
        self.shot("split")

    def t07_copy_without_https(self):
        self.cmd(self.a, "echo COPYME_$((1+1))_端", "COPYME_2_端")
        x, y, w, h = self.p.js(f"(r=>[r.x,r.y,r.width,r.height])({last(self.a)}.querySelector('.line').getBoundingClientRect())")
        self.p.drag(x + 1, y + h / 2, x + 140, y + h / 2)
        self.p.key("c", CTRL, ["copy"])
        self.p.click(term(self.b) + " .composer textarea")
        self.p.key("v", CTRL, ["paste"])
        self.until(lambda: self.value(self.b).startswith("COPYME_2_端"), "选中的文字粘到另一个终端")
        self.clear_input(self.b)
        self.p.js(f"[...{last(self.a)}.querySelectorAll('button')].find(b=>b.textContent==='复制输出').id='copy-it'")
        self.p.click("#copy-it")
        self.p.click(term(self.b) + " .composer textarea")
        self.p.key("v", CTRL, ["paste"])
        self.until(lambda: self.value(self.b).strip() == "COPYME_2_端", "「复制输出」")
        self.clear_input(self.b)

    def t08_reload_restores_everything(self):
        time.sleep(0.8)
        cards = f"[...document.querySelectorAll({json.dumps(term(self.a) + ' .card')})].map(c=>c.dataset.state+c.querySelector('.command').textContent+c.querySelector('.output').textContent.slice(-40)).join('|')"
        ra, before = self.p.rect(term(self.a)), self.p.js(cards)
        self.open()
        for n in (self.a, self.b):
            self.ready(n)
        time.sleep(0.2)
        after = self.p.js(cards)
        assert before == after, f"刷新后卡片变了：\n{before}\n{after}"
        assert all(abs(p - q) < 3 for p, q in zip(ra, self.p.rect(term(self.a)))), "布局变了"

    def t09_flood_then_ctrl_c(self):
        self.type(self.b, "yes flooding")
        self.p.wait(mode_is(self.b, "stream"), "刷屏中")
        time.sleep(3)
        t = time.time()
        self.p.key("c", CTRL)
        self.p.wait(mode_is(self.b, "idle"), "Ctrl+C 停下刷屏", 8)
        self.note = f"刷屏时 Ctrl+C 到能再输入 {1000 * (time.time() - t):.0f} ms，录像占 {sum(f.stat().st_size for f in (self.tmp / 'state/log').rglob('*') if f.is_file()) / 1e6:.1f} MB"
        self.cmd(self.b, "echo alive-$((1+1))", "alive-2")

    def t10_server_restart_reconnects(self):
        self.type(self.a, "sleep 4; echo survived")
        self.p.wait(mode_is(self.a, "stream"), "在跑")
        self.stop_server()
        self.p.wait(state_is(self.a, "retrying"), "断线后进入重连")
        self.start_server()
        self.p.wait(state_is(self.a, "open"), "服务回来后自动连上", 10)
        self.p.wait(f"{last(self.a)}?.innerText.includes('survived')", "重启服务不影响正在跑的程序", 10)
        self.cmd(self.a, "echo back-$((1+1))", "back-2")

    def t11_close_means_end(self):
        c = self.new()
        self.close_tab(c)
        self.p.wait(f"!document.querySelector({json.dumps(term(c))})", "标签页关掉")
        self.p.click("#toast button")
        self.ready(c)
        self.close_tab(c)
        self.until(lambda: c not in sessions(), "关掉几秒后终端结束", 9)
        d = self.new()
        self.type(d, "sleep 300")
        self.p.wait(mode_is(d, "stream"), "在跑")
        self.close_tab(d)
        self.p.wait("document.querySelector('dialog.ask')?.open", "有程序在跑，问一句")
        self.shot("ask")
        self.p.click("dialog.ask button[value=keep]")
        self.p.wait(f"!document.querySelector({json.dumps(term(d))})", "标签页关掉")
        self.p.wait(f"(r=>r?.classList.contains('away')&&r.classList.contains('busy')&&r.innerText.includes('sleep 在跑'))({side(d)})", "侧栏显示它在后台跑着")
        assert d in sessions(), "选了留在后台却结束了"
        self.shot("sessions")
        self.p.click(f'#sessions [data-session="{d}"]')
        self.p.wait(mode_is(d, "stream"), "从列表里重新打开")
        self.close_tab(d)
        self.p.click("dialog.ask button[value=end]")
        self.until(lambda: d not in sessions(), "选了结束就马上结束")

    def t12_exit_closes_panel(self):
        d = self.new()
        self.type(d, "exit")
        self.p.wait(f"!document.querySelector({json.dumps(term(d))})", "exit 后标签页自己关掉")

    def t13_outside_tmux(self):
        subprocess.run(["tmux", "-L", OUT, "-f", "/dev/null", "new-session", "-d", "-s", "mine", "bash --norc"], check=True)
        self.p.click('#sessions [data-session="tmux:mine"]')
        self.p.wait(state_is("tmux:mine", "open"), "接上用户自己 tmux 里的会话")
        self.p.click(term("tmux:mine"))
        self.p.text("echo raw-$((1+1))")
        self.p.key("Enter")
        self.p.wait(shows("tmux:mine", "raw-2"), "能用")
        self.close_tab("tmux:mine")
        self.p.wait("!document.querySelector('[data-session=\"tmux:mine\"].term')", "标签页关掉")
        time.sleep(0.5)
        assert "mine" in tmux("list-sessions", sock=OUT), "关标签页不能结束用户自己 tmux 里的会话"
        # 右键菜单：接上、改名、断开、删除
        out = lambda: tmux("list-sessions", "-F", "#{session_name}", sock=OUT).splitlines()
        def menu(name, act):
            x, y = self.p.center(f'#sessions [data-session="{name}"]')
            self.p.mouse("mousePressed", x, y, button="right", buttons=2, clickCount=1)
            self.p.mouse("mouseReleased", x, y, button="right", clickCount=1)
            self.p.wait("!document.querySelector('#row-menu').hidden", "右键出菜单")
            self.shot("row-menu")
            self.p.click(f"#row-menu [data-menu={act}]")
        menu("tmux:mine", "open")
        self.p.wait(state_is("tmux:mine", "open"), "接上")
        menu("tmux:mine", "rename")
        self.p.wait("document.activeElement.matches('#sessions input.rename')", "菜单里改名")
        self.p.cdp("Input.insertText", text="我的 v1.0")
        self.p.key("Enter")
        self.p.wait("!!" + side("tmux:我的 v1_0") + "&&!" + side("tmux:mine"), "侧栏换成新名字")
        assert out() == ["我的 v1_0"], f"tmux 里的真名：{out()}"
        self.p.click(term("tmux:我的 v1_0"))
        self.p.text("echo renamed-$((1+1))")
        self.p.key("Enter")
        self.p.wait(shows("tmux:我的 v1_0", "renamed-2"), "改名时没断，接着能用")
        assert "raw-2" in self.p.js(screen("tmux:我的 v1_0")), "还是原来那个"
        # 两个互换名字
        subprocess.run(["tmux", "-L", OUT, "new-session", "-d", "-s", "乙", "bash --norc"], check=True)
        self.p.wait("!!" + side("tmux:乙"), "命令行新开的自己出现")
        self.p.click('#sessions [data-session="tmux:乙"]')
        self.p.wait(state_is("tmux:乙", "open"), "两个都接上")
        time.sleep(0.2)
        self.p.wait(f"{view('tmux:乙')}.key", "认得编号")
        for a, b in (("乙", "临时"), ("我的 v1_0", "乙"), ("临时", "我的 v1_0")):
            tmux("rename-session", "-t", a, b, sock=OUT)
        self.p.wait(shows("tmux:乙", "renamed-2"), "互换了名字也不会认错")
        menu("tmux:乙", "detach")
        self.p.wait("!document.querySelector('[data-session=\"tmux:乙\"].term')", "断开")
        assert "乙" in out(), "断开不是结束"
        for name in ("乙", "我的 v1_0"):  # 没接上的、正接着的都能删
            menu(f"tmux:{name}", "kill")
            self.p.wait("document.activeElement.closest('dialog.ask')&&document.activeElement.value==='cancel'", "删之前先问，默认是取消")
            self.shot("ask-delete")
            self.p.click("dialog.ask button[value=end]")
            self.until(lambda: name not in out(), "删掉了")
            self.p.wait(f"!{side('tmux:' + name)}&&!document.querySelector({json.dumps(term('tmux:' + name))})", "页面上也没了")

    def t14_missing_can_be_reopened(self):
        time.sleep(0.6)  # 布局攒 400 ms 才存
        cwd = self.p.js(f"{view(self.a)}.cwd")
        self.p.key("F2")
        self.p.cdp("Input.insertText", text="重启前的名字")
        self.p.key("Enter")
        time.sleep(0.7)
        self.a = "重启前的名字"
        self.p.cdp("Page.navigate", url="about:blank")
        time.sleep(0.3)
        tmux("rename-session", "-t", self.a, "页面关着时改的")
        self.a = "页面关着时改的"
        self.open()
        self.ready(self.a)
        tmux("rename-session", "-t", self.a, "重启前的名字")
        self.a = "重启前的名字"
        self.p.wait(f"!!{view(self.a)}&&{view(self.a)}.panel.title==={json.dumps(self.a)}", "命令行里改的，开着的页面也跟着变")
        time.sleep(0.7)
        self.p.cdp("Page.navigate", url="about:blank")
        time.sleep(0.3)
        tmux("kill-server")
        self.open()
        self.p.wait(state_is(self.a, "missing"), "像重启过电脑一样，提示终端不在了")
        self.shot("missing")
        self.p.js("[...document.querySelectorAll(%s+' .term-overlay button')].find(b=>b.textContent==='重新打开').click()" % json.dumps(term(self.a)))
        self.ready(self.a)
        assert self.p.js(f"{view(self.a)}.cwd") == cwd, "没有回到原来的目录"
        self.p.wait(f"{side(self.a)}?.innerText.includes('重启前的名字')&&{view(self.a)}.panel.title==='重启前的名字'", "名字还在")
        self.a = "重启前的名字"
        assert self.a in tmux("list-sessions", "-F", "#{session_name}"), "名字也存回去了"

    def t15_look(self):
        self.cmd(self.a, "clear; printf '\\e[1;34mdir\\e[0m \\e[31m红\\e[0m \\e[32m绿\\e[0m \\e[33m黄\\e[0m \\e[97m亮白\\e[0m \\e[38;2;255;255;255m真白\\e[0m \\e[7m反色\\e[0m\\n'", None)
        self.cmd(self.a, "printf '│ %s │\\n' '名称     │ 状态  ' 'webterm  │ 在运行'", None)
        w = self.p.js(f"[...{last(self.a)}.querySelectorAll('.line')].map(l=>{{let r=document.createRange();r.selectNodeContents(l);return r.getBoundingClientRect().width}})")
        assert abs(w[0] - w[1]) < 1, f"中英文没对齐：{w}"
        self.cmd(self.a, "ls -la --color=always ~", None)
        self.cmd(self.a, "git status --bad", None, "failed")
        assert self.p.js("[...document.fonts].some(f=>f.family.includes('WebTerm Kai')&&f.status==='loaded')"), "楷体没加载"
        self.p.click("#settings-btn")
        self.shot("settings-look")
        self.p.click("#settings [data-page=font]")
        self.shot("settings-font")
        for latin in ("jetbrains", "fira", "maple", "menlo", "sf"):
            for cjk in ("hei", "song", "maple", "kai"):
                self.p.js(f"document.querySelector('[data-set=\"latin={latin}\"]').click()")
                self.p.js(f"document.querySelector('[data-set=\"cjk={cjk}\"]').click()")
                self.p.wait("document.fonts.status==='loaded'", "字体下载完")
                widths = f"{view(self.a)}.cards.map(c=>c.element).filter(e=>e.innerText.includes('在运行')).flatMap(e=>[...e.querySelectorAll('.line')]).map(l=>{{let r=document.createRange();r.selectNodeContents(l);return r.getBoundingClientRect().width}})"
                until = time.time() + 8  # 字体到了还要重新量一次宽度，忙的时候会晚一点
                while abs((w := self.p.js(widths))[0] - w[1]) >= 1:
                    assert time.time() < until, f"{latin}+{cjk} 中英文没对齐：{w}"
                    time.sleep(0.05)
        self.p.click('[data-set="latin=custom"]')
        self.p.click("[data-set=latinCustom]")
        self.p.text("No Such Font")
        self.p.key("Enter")
        self.p.wait("[...document.querySelectorAll('.missing-font')].some(n=>!n.hidden&&n.textContent.includes('没找到'))", "字体名不对会说")
        self.p.click('[data-set="latin=jetbrains"]')
        x, y, w, h = self.p.rect("[data-set=size]")
        self.p.drag(x + 3, y + h / 2, x + w * 0.6, y + h / 2)
        size = self.p.js("prefs.size")
        assert 18 <= size <= 23, size
        self.p.click('[data-set="weight=400"]')
        self.p.wait(f"(o=>o.fontSize==={size}&&String(o.fontWeight)==='400')({view(self.a)}.term.options)&&getComputedStyle({last(self.a)}.querySelector('.line')).fontSize==='{size}px'", "字号粗细用上了")
        self.shot("settings-font-big")
        self.p.js("document.querySelector('.reset').click()")
        assert self.p.js("prefs.size") == 13 and self.p.js("prefs.cjk") == "kai", "恢复默认"
        self.p.click("#settings [data-page=term]")
        self.p.click('[data-set="fold=20"]')
        self.shot("settings-term")
        self.p.click("#settings [data-page=app]")
        self.shot("settings-app")
        self.p.click("#settings [data-page=look]")
        for theme in ("light", "paper", "mint", "dark", "night"):
            self.p.click(f'[data-set="theme={theme}"]')
            time.sleep(0.3)
            self.p.click("#settings .done")
            self.p.wait("!document.querySelector('#settings').open", "关掉设置")
            time.sleep(0.1)
            assert self.focused_input(self.a), "关掉设置后焦点要回到输入框"
            self.shot(f"look-{theme}")
            self.p.click("#settings-btn")
        self.p.key("Escape")
        self.cmd(self.a, "seq 30", None)
        assert self.p.js(f"{last(self.a)}.querySelectorAll('.line').length") == 12, "折叠行数没生效"
        self.open()
        self.ready(self.a)
        assert self.p.js("document.documentElement.dataset.theme") == "night" and self.p.js("prefs.fold") == "20", "刷新后设置没记住"

    def t17_rename(self):
        self.p.wait(f"!!{side(self.a)}", "侧栏列出来")
        self.p.js(f"{side(self.a)}.querySelector('.name').id='row-name'")
        x, y = self.p.center("#row-name")
        for n in (1, 2):
            self.p.mouse("mousePressed", x, y, button="left", buttons=1, clickCount=n)
            self.p.mouse("mouseReleased", x, y, button="left", clickCount=n)
        self.p.wait("document.activeElement.matches('#sessions input.rename')", "双击侧栏的名字能改")
        self.p.cdp("Input.insertText", text="训练 日志")
        time.sleep(4.5)  # 等一次定时刷新，输入框不能被冲掉
        assert self.p.js("document.activeElement.value") == "训练 日志"
        self.p.key("Enter")
        self.a = "训练 日志"
        self.p.wait(f"{view(self.a)}?.panel.title==='训练 日志'&&{side(self.a)}?.innerText.includes('训练 日志')&&document.title.startsWith('训练 日志')", "标签、侧栏、窗口标题都改了")
        assert "训练 日志" in tmux("list-sessions", "-F", "#{session_name}").splitlines(), "tmux 里的名字也改了"
        time.sleep(0.1)
        assert self.focused_input(self.a), "改完名焦点回到输入框"
        self.cmd(self.a, "cd /", "")
        assert self.p.js(f"{view(self.a)}.panel.title") == "训练 日志", "换目录不该改掉自己起的名字"
        self.p.key("F2")
        self.p.wait("document.activeElement.matches('input.rename')", "F2 改名")
        self.p.cdp("Input.insertText", text="不要这个")
        self.p.key("Escape")
        self.p.wait(f"{view(self.a)}.panel.title==='训练 日志'", "Esc 放弃")
        self.p.key("s", ALT)
        self.p.wait("document.body.classList.contains('rail')", "Alt+S 收起侧栏")
        self.shot("rail")
        self.p.key("F2")
        self.p.wait("document.activeElement.matches('.tab input.rename')", "侧栏收起时在标签上改")
        self.p.js("document.activeElement.value=''")
        self.p.key("Enter")
        self.p.wait("[...window.webterm.views.keys()].includes('t1')", "清空就回到自动的名字")
        self.a = "t1"
        self.p.wait(f"{view(self.a)}.panel.title==='/'", "显示目录名")
        self.p.key("s", ALT)
        self.cmd(self.a, "cd ~", "")

    def t18_drag_from_side(self):
        b = self.new()
        self.p.js(f"window.webterm.dock().getPanel('cards:{b}').api.close()")  # 只关标签，留在后台
        self.p.wait(f"{side(b)}?.classList.contains('away')", "在后台")
        x, y, w, h = self.p.rect(term(self.a))
        self.p.drag(*self.p.center(f'#sessions [data-session="{b}"] .badge'), x + w * 0.95, y + h / 2)
        self.ready(b)
        ra, rb = self.p.rect(term(self.a)), self.p.rect(term(b))
        assert rb[0] >= ra[0] + ra[2] - 2 and rb[2] > 200, f"没停在右边：{ra} {rb}"
        self.p.drag(*self.p.center(f'#sessions [data-session="{b}"] .badge'), ra[0] + ra[2] / 2, ra[1] + ra[3] * 0.95)
        self.p.wait(f"(r=>r.y>{ra[1] + 100})({view(b)}.element.getBoundingClientRect())", "已经开着的也能拖，换到下面")
        self.shot("app")

    def t19_shortcuts(self):
        n = self.p.js("window.webterm.dock().panels.length")
        self.p.js(f"{view(self.a)}.panel.setActive()")
        self.p.key("n", ALT)
        self.p.wait(f"window.webterm.dock().panels.length==={n + 1}", "Alt+N 新建")
        c = self.p.js("window.webterm.dock().activePanel.view.content.name")
        self.ready(c)
        self.p.cdp("Input.dispatchKeyEvent", type="rawKeyDown", key="1", code="Digit1", windowsVirtualKeyCode=49, modifiers=ALT)
        self.p.wait(f"window.webterm.dock().activePanel.view.content.name==={json.dumps(self.a)}", "Alt+1 切到第一个")
        assert self.value(self.a) == "", "快捷键的字漏进输入框了"
        self.p.click("#settings-btn")
        self.p.click("#settings [data-page=keys]")
        self.shot("settings-keys")
        self.p.click("[data-key=new]")
        self.p.key("x")
        assert self.p.js("recording") == "new", "光一个字母不能当快捷键"
        self.p.key("k", CTRL)
        self.p.wait("keyFor('new')==='Ctrl+KeyK'", "改成 Ctrl+K")
        self.p.click("[data-key=close]")
        self.p.key("k", CTRL)
        self.p.wait("keyFor('close')==='Ctrl+KeyK'&&keyFor('new')===''", "撞了就从原来那个拿走")
        self.p.key("Escape")
        self.p.wait("!document.querySelector('#settings').open", "Esc 关掉设置")
        self.p.js(f"{view(c)}.panel.setActive()")
        self.p.key("k", CTRL)
        self.p.wait(f"!document.querySelector({json.dumps(term(c))})", "新的快捷键管用")

    def node(self, path):
        return f"[...document.querySelectorAll('.tree .node')].find(n=>n.dataset.path==={json.dumps(str(path))})"

    def click_node(self, path, act=None):
        # 找到就当场标上：刚换了终端的话，树马上会整个换掉
        self.p.wait(f"(n=>{{if(!n)return false;document.querySelectorAll('#target').forEach(o=>o.removeAttribute('id'));n.scrollIntoView({{block:'nearest'}});n.id='target';return true}})({self.node(path)})", f"树里有 {path}")
        x, y, w, h = self.p.rect("#target")
        if not act:
            self.p.mouse("mousePressed", x + w * 0.4, y + h / 2, button="left", buttons=1, clickCount=1)
            return self.p.mouse("mouseReleased", x + w * 0.4, y + h / 2, button="left", clickCount=1)
        self.p.mouse("mouseMoved", x + w * 0.4, y + h / 2)
        self.p.js(f"[...{self.node(path)}.querySelectorAll('.acts button')].find(b=>b.textContent==={json.dumps(act)}).id='act'")
        self.p.click("#act")
        self.p.js("document.querySelector('#act')?.removeAttribute('id')")

    def names(self):
        return self.p.js("[...document.querySelectorAll('.tree .node .name')].map(n=>n.textContent)")

    def t20_file_tree(self):
        h = self.home
        (h / "proj/src/deep/er").mkdir(parents=True)
        (h / "proj/node_modules/x").mkdir(parents=True)
        (h / "proj/data").mkdir()
        for i in (1, 2, 10):
            (h / f"proj/data/第{i}章.txt").write_text(f"第 {i} 章\n" * 60)
        (h / "proj/src/main.py").write_text("import os\n\n\ndef main():\n    print('你好，世界')\n")
        (h / "proj/.env").write_text("A=1\n")
        (h / "proj/page.html").write_text("<script>window.pwned=1</script>\n")
        shutil.copy(ROOT / "static/icon-192.png", h / "proj/图 标.png")
        self.cmd(self.a, "cd ~/proj", "")
        self.p.key("e", ALT)
        self.p.wait("!document.querySelector('#files').hidden", "Alt+E 打开文件栏")
        self.p.wait(f"!!{self.node(h / 'proj/data')}", "显示终端所在的文件夹")
        assert sorted(self.names()[:3]) == ["data", "node_modules", "src"], self.names()
        assert "3 项" in self.p.js(f"{self.node(h / 'proj/data')}.innerText")
        self.click_node(h / "proj/data")
        self.p.wait(f"!!{self.node(h / 'proj/data/第10章.txt')}", "点一下展开")
        shown = self.names()
        assert shown.index("第2章.txt") < shown.index("第10章.txt"), f"数字按大小排：{shown}"
        self.click_node(h / "proj/data")
        self.p.wait(f"!{self.node(h / 'proj/data/第1章.txt')}", "再点收起")
        self.p.click("#files [title='全部再展开一层']")
        self.p.wait(f"!!{self.node(h / 'proj/src/deep')}&&!!{self.node(h / 'proj/data/第1章.txt')}", "一起展开一层")
        assert not self.p.js(f"!!{self.node(h / 'proj/node_modules/x')}"), "node_modules 不跟着展开"
        self.p.click("#files [title='全部再展开一层']")
        self.p.wait(f"!!{self.node(h / 'proj/src/deep/er')}", "再展开一层")
        self.p.wait(f"!!{self.node(h / 'proj/.env')}", "隐藏文件平时就显示")
        assert self.names()[-1] == ".env", f"排在最后：{self.names()}"
        self.p.click("#files [title='不显示点开头的隐藏文件']")
        self.p.wait(f"!{self.node(h / 'proj/.env')}", "点眼睛就不显示")
        self.shot("files")

    def t21_file_tree_and_terminal(self):
        h = self.home
        self.click_node(h / "proj/src", "进入")
        self.p.wait(f"{view(self.a)}.cwd==={json.dumps(str(h / 'proj/src'))}", "进入就是 cd")
        self.p.wait(f"{self.node(h / 'proj/src')}?.classList.contains('here')", "树不换根，标出现在在哪")
        assert self.p.js(f"!!{self.node(h / 'proj/data')}"), "cd 进子文件夹，外面的还看得到"
        assert self.focused_input(self.a)
        self.p.text("cat")
        self.click_node(h / "proj/图 标.png", "填入")
        self.p.wait(f"{view(self.a)}.composer.input.value.length>5", "填进输入框")
        assert self.value(self.a) == f"cat '{h}/proj/图 标.png' ", self.value(self.a)
        self.clear_input(self.a)
        self.click_node(h / "proj/src/main.py", "填入")
        assert self.value(self.a) == "main.py ", self.value(self.a)
        self.clear_input(self.a)
        self.cmd(self.a, "touch 刚建的.txt", "")
        self.p.wait(f"!!{self.node(h / 'proj/src/刚建的.txt')}", "命令跑完，新文件自己出来", 3)
        # 名字里藏着 Esc 序列，填进去也只是个名字
        evil = "x\x1b[201~; cd; touch pwned #'"
        (h / "proj/src" / evil).mkdir()
        self.cmd(self.a, "true", "")
        self.click_node(f"{h}/proj/src/{evil}", "进入")
        self.p.wait(f"{view(self.a)}.cwd.endsWith('pwned #\\'')", "怪名字也进得去")
        assert not (h / "pwned").exists(), "文件名里的内容被当成命令跑了"
        self.cmd(self.a, "cd /usr", "")
        self.p.wait(f"!!{self.node('/usr/bin')}&&!{self.node(h / 'proj/data')}", "去了别处就换一棵树")
        self.p.click("#files .crumbs button:first-child")
        self.p.wait(f"!!{self.node('/etc')}&&!!{self.node('/usr/bin')}", "点上面的路径往上走，原来那支还开着")
        (h / "many").mkdir()
        for i in range(2100):
            (h / f"many/{i:04}").mkdir()
        (h / "many/zz/.藏着").mkdir(parents=True)
        self.cmd(self.a, "cd ~/many/zz/.藏着", "")
        self.p.wait(f"{self.node(h / 'many/zz/.藏着')}?.classList.contains('here')", "东西太多、或者是隐藏的，自己在的地方也看得到")
        self.p.wait("document.querySelector('.tree').innerText.includes('没列出来')", "说清楚没列全")
        self.cmd(self.a, "cd ~/proj", "")
        self.p.wait(f"!!{self.node(h / 'proj/page.html')}", "回来")
        # 换到另一个终端，树也换
        self.p.js("createSession({direction:'right'});true")
        self.p.wait("window.webterm.views.size===2", "第二个终端")
        b = self.ready(self.p.js("[...window.webterm.views.keys()][1]"))
        self.cmd(b, "cd /usr/bin", "")
        self.p.wait("document.querySelector('.crumbs button:last-child').textContent==='bin'", "跟着第二个")
        self.p.js(f"{view(self.a)}.panel.setActive()")
        self.p.wait(f"!!{self.node(h / 'proj/page.html')}", "切回来，跟着第一个")

        # 程序在跑：不能 cd，但路径能填给它
        self.type(self.a, "cat")
        self.p.wait(mode_is(self.a, "stream"), "cat 在等输入")
        self.p.wait(f"{self.node(h / 'proj/src')}?.textContent.includes('填入')&&!{self.node(h / 'proj/src')}.textContent.includes('进入')", "跑着程序时没有「进入」", 2)
        self.click_node(h / "proj/page.html", "填入")
        self.p.wait(f"{last(self.a)}.innerText.includes('page.html')", "路径给了正在跑的程序")
        self.p.key("c", CTRL)
        self.p.wait(mode_is(self.a, "idle"), "停下")
        # 用户自己 tmux 里的，也跟
        subprocess.run(["tmux", "-L", OUT, "-f", "/dev/null", "new-session", "-d", "-s", "mine", "-c", "/usr", "bash --norc"], check=True)
        self.p.click('#sessions [data-session="tmux:mine"]')
        self.p.wait(f"!!{self.node('/usr/bin')}", "自己 tmux 里的会话也跟着走")
        self.p.js(f"{view(self.a)}.panel.setActive()")

    def t22_peek(self):
        h = self.home
        self.click_node(h / "proj/page.html")
        self.p.wait("document.querySelector('#peek .text')?.textContent.includes('<script>')", "网页按文字显示")
        assert self.p.js("window.pwned") is None
        self.p.js(f"place.open.add({json.dumps(str(h / 'proj/src'))});loadFiles();true")
        self.click_node(h / "proj/src/main.py")
        self.p.wait("document.querySelector('#peek .text')?.textContent.includes('你好，世界')", "看代码")
        assert self.p.js("document.querySelector('#peek .numbers').textContent").split() == ["1", "2", "3", "4", "5"]
        self.shot("files-text")
        self.click_node(h / "proj/图 标.png")
        self.p.wait("document.querySelector('#peek img')?.naturalWidth===192", "看图片")
        self.shot("files-image")
        self.p.js("setPrefs({theme:'night'});true")
        time.sleep(0.4)
        self.shot("files-night")
        self.p.key("Escape")
        self.p.wait("document.querySelector('#peek').hidden&&!document.querySelector('#files').hidden", "Esc 先关内容")
        self.p.key("Escape")
        self.p.wait(f"document.activeElement==={view(self.a)}.composer.input", "再按回到终端")
        self.open()
        self.ready(self.a)
        self.p.wait("!document.querySelector('#files').hidden&&document.querySelectorAll('.tree .node').length>3", "刷新后还开着")
        self.p.key("e", ALT)
        self.p.wait("document.querySelector('#files').hidden", "Alt+E 关掉")
        assert self.focused_input(self.a)

    def t23_english(self):
        """设置里换成 English：页面重新载入，走一遍所有地方，一个汉字都不该剩；换回中文也行。"""
        CJK = "/[\\u4e00-\\u9fff]/"
        self.p.wait("window.webterm.views.size>0", "第一个终端")
        self.a = self.p.js("[...window.webterm.views.keys()][0]")
        self.ready(self.a)
        left = {}
        def clean(where):
            self.shot("en-" + where)
            found = self.p.js("""[...document.querySelectorAll('body *')].filter(n=>n.checkVisibility()).flatMap(n=>
              [...[...n.childNodes].filter(c=>c.nodeType===3).map(c=>c.data), n.title, n.placeholder, n.getAttribute('aria-label')])
              .filter(s=>s&&%s.test(s)&&!s.includes('永和九年')&&s!=='简体中文'&&!s.includes('项目 文件夹'))""" % CJK)
            if found:
                left[where] = found
        def pick(lang):
            self.p.click("#settings-btn")
            self.p.wait("document.querySelector('#settings').open", "设置打开")
            self.p.click("#settings [data-page=look]")
            self.p.click(f"#settings [data-set='lang={lang}']")
            self.p.wait(f"document.documentElement?.lang.startsWith('{lang}')&&!!document.querySelector('#settings[open]')", f"换成 {lang}，还停在设置里")
        assert self.p.js("document.documentElement.lang") == "zh-CN", "跟随浏览器"
        pick("en")
        for page in ("look", "font", "term", "files", "news", "keys", "app", "help"):
            self.p.click(f"#settings [data-page={page}]")
            clean("settings-" + page)
        self.p.key("Escape")
        self.ready(self.a)
        for line, shown in (("seq 60", "Show 36 more lines above"), ("false", "Failed, exit code 1"), ("sleep 1.2", "1.2 s")):
            self.type(self.a, line)
            self.p.wait(f"document.body.innerText.includes({json.dumps(shown)})", shown)
            self.p.wait(mode_is(self.a, "idle"), "跑完")
        self.type(self.a, "sleep 30")
        self.p.wait("document.body.innerText.includes('keys go straight to it')", "运行中的说明")
        clean("running")
        self.p.click(term(self.a) + " .stop")
        self.p.wait("document.body.innerText.includes('Stopped')", "停下")
        tmux("new-session", "-d", "-s", "mine", "bash --norc", sock=OUT)
        self.p.wait("!!" + side("tmux:mine"), "自己的 tmux")
        self.p.key("e", ALT)
        self.p.wait("document.querySelectorAll('.tree .node').length>1", "文件栏")
        self.p.js("document.querySelector('.tree').click()")
        clean("files")
        self.p.click("#arrange-btn")
        clean("arrange")
        self.p.js("showRowMenu('tmux:mine',60,200)")
        clean("row-menu")
        self.p.click("#row-menu [data-menu=kill]")
        self.p.wait("!!document.querySelector('dialog.ask')", "先问")
        clean("ask")
        self.p.click("dialog.ask button[value=cancel]")
        error = self.p.js("api('POST','/api/file',{path:'/root/x'}).catch(e=>e.message)")
        assert error == "No permission", f"服务端的话也是英文：{error}"
        self.new()
        self.p.js("document.querySelector('.dv-active-group .dv-active-tab .tab button').click()")
        self.p.wait("document.querySelector('#toast').innerText.includes('Terminal closed')", "关闭的提示")
        clean("closed")
        self.p.js("document.querySelector('#toast button').click()")
        assert not left, left
        fits = "(f=>f.scrollWidth<=f.clientWidth&&[...f.children].every(b=>b.scrollWidth<=b.clientWidth+1))(document.querySelector('#side footer'))"
        for width in (180, 200, 232):
            self.p.js(f"setPrefs({{side:{width}}});true")
            self.p.wait(fits, f"侧栏 {width}px 时底下的按钮放得下")
            self.shot(f"en-side-{width}")
        pick("zh")
        assert self.p.js("document.querySelector('#new').innerText").startswith("新建终端")

    def find(self, text):
        self.p.js("finder.input.value=''")
        self.p.click(".find input")
        self.p.text(text)

    def t24_find(self):
        self.ready(self.a)
        self.cmd(self.a, "seq 1 9 | sed s/^/Apple/", None)
        self.type(self.a, "seq 200")
        self.p.wait(f"{last(self.a)}.dataset.state==='ok'", "长输出")
        self.p.key("f", CTRL | SHIFT)
        self.p.wait("!!document.activeElement.closest('.find')", "打开搜索")
        count = lambda text: self.p.wait(f"document.querySelector('.find .count').textContent==={json.dumps(text)}", f"数目 {text}")
        now = "[...CSS.highlights.get('found-now')].map(r=>r.toString()+'@'+r.startContainer.parentElement.closest('.line,.command').textContent).join()"
        self.find("apple")
        count("10 / 10")
        assert self.p.js(now) == "Apple@Apple9", self.p.js(now)
        self.p.key("Enter")
        count("9 / 10")
        assert self.p.js(now) == "Apple@Apple8"
        self.p.key("Enter", SHIFT)
        count("10 / 10")
        self.shot("find-cards")
        self.find("17")  # 有些在折叠起来的部分里：17、117、170–179
        count("12 / 12")
        self.p.key("Enter", SHIFT)
        count("1 / 12")
        assert self.p.js(now) == "17@17" and self.p.js("(r=>r.top>0&&r.bottom<innerHeight)([...CSS.highlights.get('found-now')][0].getBoundingClientRect())"), "转一圈回到第一处，而且看得见"
        self.find("没有这个")
        count("没找到")
        self.p.key("Escape")
        self.p.wait(f"document.activeElement==={view(self.a)}.composer.input&&!CSS.highlights.get('found').size", "Esc 关掉，回到输入框")
        # 用户自己的 tmux：交给 tmux 找
        tmux("new-session", "-d", "-s", "mine", "bash --norc", sock=OUT)
        self.p.wait("!!" + side("tmux:mine"), "侧栏出现")
        self.p.click('#sessions [data-session="tmux:mine"]')
        self.p.wait(state_is("tmux:mine", "open"), "接上")
        self.p.click(term("tmux:mine"))
        self.p.text("seq 300")
        self.p.key("Enter")
        self.p.wait(shows("tmux:mine", "300"), "输出")
        self.p.key("f", CTRL | SHIFT)
        self.find("123")
        count("1 处")
        self.p.wait(shows("tmux:mine", "123"), "翻到那一处")
        self.shot("find-tmux")
        self.p.key("Escape")
        self.p.wait(shows("tmux:mine", "300"), "关掉就回到最底下")
        self.p.text("echo ok-$((1+1))")
        self.p.key("Enter")
        self.p.wait(shows("tmux:mine", "ok-2"), "接着能打字")

    def t25_upload(self):
        (self.home / "up/里 面").mkdir(parents=True)
        self.p.js(f"openSession({json.dumps(self.a)},undefined,{{}});true")
        self.ready(self.a)
        self.cmd(self.a, "cd ~/up", "")
        def drop(sel, *names, kinds=("dragover", "drop")):
            self.p.js(f"""(()=>{{const d=new DataTransfer(),t=document.querySelector({json.dumps(sel)});
              for(const n of {json.dumps(names)})d.items.add(new File(['内容 '+n],n));
              for(const k of {json.dumps(kinds)})t.dispatchEvent(new DragEvent(k,{{dataTransfer:d,bubbles:true,cancelable:true}}));return true}})()""")
        drop(term(self.a), "x", kinds=("dragover",))
        self.p.wait(f"document.querySelector({json.dumps(term(self.a))}).dataset.drop.includes('up')", "说清楚会传到哪")
        self.shot("drop")
        drop(term(self.a), "甲 乙.txt", "b.txt")
        self.until(lambda: (self.home / "up/b.txt").exists() and (self.home / "up/甲 乙.txt").exists(), "两个都传到了")
        assert (self.home / "up/甲 乙.txt").read_text() == "内容 甲 乙.txt"
        self.p.wait(f"{view(self.a)}.composer.input.value.trim()==={json.dumps(chr(39) + '甲 乙.txt' + chr(39) + ' b.txt')}", "路径填进输入框")
        assert not self.p.js("!!document.querySelector('[data-drop]')")
        self.p.js("setFiles(true);true")
        folder = self.home / "up/里 面"
        self.p.wait(f"!!{self.node(folder)}", "文件栏")
        drop(f'#files .node[data-path="{folder}"]', "c.txt")
        self.until(lambda: (folder / "c.txt").exists(), "拖到文件夹上就传进去")
        drop("#files .tree", "b.txt")
        self.until(lambda: (self.home / "up/b (1).txt").exists(), "重名不覆盖")
        self.p.wait(f"!!{self.node(self.home / 'up/b (1).txt')}", "文件栏里马上看得到")

    def t26_news(self):
        """跑完了、停下来等你了：侧栏标出来；不在看的时候弹通知。"""
        self.p.cdp("Page.addScriptToEvaluateOnNewDocument", source="""
          window.popped=[]; window.Notification=class{static permission='granted'; constructor(title,o){popped.push(title+'|'+o.body);this.title=title;window.lastNote=this} close(){}};
          window.away=false; const real=document.hasFocus.bind(document); document.hasFocus=()=>!window.away&&real();""")
        time.sleep(0.7)  # 等布局存好
        self.p.cdp("Page.navigate", url=f"http://127.0.0.1:{self.port}/")  # 127.0.0.1 算安全的网址，才有通知
        self.p.wait("document.readyState==='complete'&&!!window.webterm", "页面加载")
        self.ready(self.a)
        fake = self.home / "claude"  # 画面一直动 18 秒，然后停下来等
        fake.write_text("import time\nfor i in range(36):\n    print(f'\\rworking {i}', end='', flush=True); time.sleep(.5)\ntime.sleep(60)\n")
        tmux("new-session", "-d", "-s", "聊天", f"python3 {fake}", sock=OUT)
        self.type(self.a, "sleep 11")
        b = self.new()
        self.p.wait(f"{side(self.a)}?.classList.contains('unread')", "跑完了，侧栏标出来", timeout=25)
        assert "跑完了 · 1" in self.p.js(f"{side(self.a)}.innerText"), self.p.js(f"{side(self.a)}.innerText")
        assert "跑完了" in self.p.js("document.querySelector('#toast').innerText"), "正开着网页就用提示条"
        assert self.p.js("document.title").startswith("(1) ") and self.p.js("popped") == []
        self.shot("news")
        self.p.js("away=true")
        self.p.wait(f"{side('tmux:聊天')}?.classList.contains('unread')&&popped.length===1", "停下来等你，人不在就弹通知", timeout=25)
        assert self.p.js("popped") == ["聊天|claude 停下来了，在等你"], self.p.js("popped")
        self.p.js("away=false")
        self.p.click(f'#sessions [data-session="{self.a}"]')
        self.p.wait(f"!{side(self.a)}.classList.contains('unread')", "看过就不标了")
        self.p.js("lastNote.onclick()")
        self.p.wait(state_is("tmux:聊天", "open"), "点通知就打开它")
        self.p.wait("!document.querySelector('.row.unread')&&!document.title.startsWith('(')", "都看过了")
        assert b

    def t28_folders_and_trash(self):
        top, trash = self.home / "edit", self.home / ".local/share/Trash/files"
        (top / "src/deep").mkdir(parents=True)
        for name in ("a.txt", "b.txt", "src/main.py"):
            (top / name).write_text(name)
        self.cmd(self.a, "cd ~/edit", "")
        self.p.js("setFiles(true);true")
        self.p.wait(f"!!{self.node(top / 'src')}&&{self.node(top / 'src')}.classList.contains('here')===false", "文件栏")
        menu = lambda act: self.p.click(f"#row-menu [data-menu={act}]")
        def right_click(path):
            self.p.wait(f"!!{self.node(path)}", str(path))
            x, y, w, h = self.p.js(f"(r=>[r.x,r.y,r.width,r.height])({self.node(path)}.getBoundingClientRect())")
            for kind in ("mousePressed", "mouseReleased"):
                self.p.mouse(kind, x + w * 0.4, y + h / 2, button="right", clickCount=1)
        # 上面的按钮：建在终端所在的文件夹里；打字的时候文件栏自己刷新，不打断
        self.p.click("#files [title='在终端所在的文件夹里新建文件夹']")
        self.p.wait("document.activeElement.matches('.tree input')", "出现输入框")
        self.p.text("新 的")
        (top / "c.txt").write_text("c")
        self.p.js("loadFiles().then(()=>true)")
        assert self.p.js("document.activeElement.value") == "新 的"
        self.shot("new-folder")
        self.p.key("Enter")
        self.p.wait(f"document.activeElement==={self.node(top / '新 的')}&&!!{self.node(top / 'c.txt')}&&!document.querySelector('.tree input')", "建好了，选中它")
        assert (top / "新 的").is_dir()
        # 右键：建在那个文件夹里；重名了接着改；Esc 放弃
        right_click(top / "src")
        self.shot("file-menu")
        menu("mkdir")
        self.p.wait("document.activeElement.matches('.tree input')", "出现输入框")
        self.p.text("deep")
        self.p.key("Enter")
        self.p.wait("document.querySelector('#toast').innerText.includes('已经有同名的了')&&document.activeElement.value==='deep'", "重名")
        self.p.text("er")
        self.p.key("Enter")
        self.p.wait(f"!!{self.node(top / 'src/deeper')}", "建在里面")
        self.p.click("#files [title='在终端所在的文件夹里新建文件夹']")
        self.p.wait("document.activeElement.matches('.tree input')", "出现输入框")
        self.p.text("不要")
        self.p.key("Escape")
        self.p.wait("!document.querySelector('.tree input')", "放弃")
        assert not (top / "不要").exists() and not self.p.js("files.hidden")
        # 删除：文件、有东西的文件夹，都进回收站，能撤销
        self.click_node(top / "src/main.py")
        self.p.wait("!peek.hidden", "正在看这个文件")
        asks = lambda title: self.p.wait(f"document.querySelector('dialog.ask[open] h2')?.textContent==={json.dumps(title)}", "先问")
        gone = "!document.querySelector('dialog.ask')"
        right_click(top / "src")
        menu("trash")
        asks("删除文件夹「src」？")
        self.shot("ask-delete")
        self.p.key("Enter")  # 焦点在「取消」上
        self.p.wait(gone, "回车是取消")
        time.sleep(0.2)
        assert (top / "src/main.py").exists() and not (trash / "src").exists()
        right_click(top / "src")
        menu("trash")
        asks("删除文件夹「src」？")
        self.p.click("dialog.ask button[value=end]")
        self.p.wait(f"!{self.node(top / 'src')}&&peek.hidden&&document.querySelector('#toast').innerText.includes('「src」移到了回收站')", "没了，看着的文件也关掉")
        self.shot("trashed")
        assert (trash / "src/main.py").exists() and not (top / "src").exists()
        self.p.click("#toast button")
        self.p.wait(f"!!{self.node(top / 'src/main.py')}", "撤销就回来，原来展开的还展开着")
        assert (top / "src/main.py").read_text() == "src/main.py" and not (trash / "src").exists()
        self.p.js(f"{self.node(top / 'a.txt')}.focus();true")
        self.p.key("Delete")
        asks("删除「a.txt」？")
        self.p.key("Escape")
        self.p.wait(f"{gone}&&document.activeElement==={self.node(top / 'a.txt')}", "Esc 也是取消")
        assert (top / "a.txt").exists()
        self.p.key("Delete")
        asks("删除「a.txt」？")
        self.p.click("dialog.ask button[value=end]")
        self.p.wait(f"!{self.node(top / 'a.txt')}&&document.activeElement==={self.node(top / 'b.txt')}", "Delete 键，然后轮到下一个")
        assert (trash / "a.txt").exists() and (top / "b.txt").exists()
        # 终端自己在的文件夹不给删
        self.p.js("setRoot(place.root.split('/').slice(0,-1).join('/'));true")
        right_click(top)
        menu("trash")
        self.p.wait("document.querySelector('#toast').innerText.includes('终端正在这个文件夹里')", "拦下来")
        assert top.exists()
        # ⋯ 按钮，点不会顺带打开文件
        self.p.js(f"{self.node(top / 'b.txt')}.focus();{self.node(top / 'b.txt')}.id='b-txt';true")
        self.p.click("#b-txt .more")
        self.p.wait("!document.querySelector('#row-menu').hidden&&peek.hidden", "菜单")
        self.p.key("Escape")
        self.p.js("setFiles(false);true")

    def t29_reorder(self):
        b, c = self.new(), self.new()
        for name in ("x", "y"):
            tmux("new-session", "-d", "-s", name, "bash --norc", sock=OUT)
        self.p.wait(f"!!{side('tmux:x')}&&!!{side('tmux:y')}", "侧栏出现", timeout=10)
        order = "[...document.querySelectorAll('#sessions .row')].map(r=>r.dataset.session)"
        assert self.p.js(order) == [self.a, b, c, "tmux:x", "tmux:y"], self.p.js(order)
        def move(name, target, part):
            x, y, w, h = self.p.rect(f'#sessions [data-session="{target}"]')
            self.p.drag(*self.p.center(f'#sessions [data-session="{name}"] .badge'), x + w / 2, y + h * part)
        # 拖到半路停住，看那条线
        self.p.js(f"dragged={json.dumps(c)};true")
        x, y, w, h = self.p.rect(f'#sessions [data-session="{self.a}"]')
        self.p.js(f"sideList.dispatchEvent(new DragEvent('dragover',{{clientX:{x + 20},clientY:{y + 3},dataTransfer:new DataTransfer(),bubbles:true,cancelable:true}}));true")
        assert self.p.js(f"{side(self.a)}.classList.contains('spot-before')")
        self.shot("reorder")
        self.p.js("dragged=null;markSpot(null);true")
        tabs = self.p.js("window.webterm.dock().panels.map(p=>p.id)")
        move(c, self.a, 0.2)
        self.p.wait(f"JSON.stringify({order})==={json.dumps(json.dumps([c, self.a, b, 'tmux:x', 'tmux:y'], separators=(',', ':'), ensure_ascii=False))}", "拖到最前面")
        move(c, self.a, 0.8)
        move(c, "tmux:x", 0.8)  # 自己的和 tmux 的各排各的：拖过界就放在自己这边的最后
        want = [self.a, b, c]
        self.p.wait(f"JSON.stringify({order}.slice(0,3))==={json.dumps(json.dumps(want, separators=(',', ':')))}", "放在自己这边的最后")
        move(b, self.a, 0.1)
        move("tmux:y", "tmux:x", 0.2)
        want = [b, self.a, c, "tmux:y", "tmux:x"]
        same = f"JSON.stringify({order})==={json.dumps(json.dumps(want, separators=(',', ':')))}"
        self.p.wait(same, "都排好了")
        assert self.p.js("window.webterm.dock().panels.map(p=>p.id)") == tabs and not self.p.js("!!document.querySelector('.spot-before,.spot-after')"), "右边的不动"
        self.until(lambda: json.loads((self.tmp / "state/order.json").read_text())[0].startswith("own"), "存在服务器上")
        self.p.js("refreshSessions().then(()=>new Promise(r=>setTimeout(r,100))).then(()=>true)")
        assert self.p.js(same), "刷新列表以后不变"
        self.open()
        self.p.wait(same, "重新打开还是这样")
        d = self.new()
        want.insert(3, d)
        self.p.wait(f"JSON.stringify({order})==={json.dumps(json.dumps(want, separators=(',', ':')))}", "新开的在自己这边的最后")
        self.p.cdp("Input.dispatchKeyEvent", type="rawKeyDown", key="1", code="Digit1", windowsVirtualKeyCode=49, modifiers=ALT)
        self.p.wait(f"window.webterm.dock().activePanel.view.content.name==={json.dumps(b)}", "Alt+1 是新的第一个")
        # 往右拖还是分屏
        self.p.wait(f"(r=>r.y<100)(document.querySelector({json.dumps(term(b))}).getBoundingClientRect())", "切过去的那个摆好了")
        x, y, w, h = self.p.rect(term(b))
        self.p.drag(*self.p.center(f'#sessions [data-session="{self.a}"] .badge'), x + w * 0.95, y + h / 2)
        self.p.wait(f"(r=>r.x>{x + 100}&&r.width>100)(document.querySelector({json.dumps(term(self.a))}).getBoundingClientRect())", "拖到右边分屏")

    def t30_twins(self):
        """同一个文件夹里开了几个，也分得清。"""
        b = self.new()
        name = lambda s: self.p.js(f"{side(s)}.querySelector('.name').textContent")
        info = lambda s: f"{side(s)}?.querySelector('.info').textContent"
        self.p.wait(f"{side(self.a)}.querySelector('.name').textContent==='home 1'&&{side(b)}.querySelector('.name').textContent==='home 2'", "两个都在 home，带上编号")
        tabs = "[...document.querySelectorAll('.tab span')].map(n=>n.textContent).join()"
        self.p.wait(f"{tabs}==='home 1,home 2'", "标签上也是")
        assert self.p.js(f"{side(b)}.querySelector('.badge').textContent") == "h2"
        go = lambda s: (self.p.js(f"openSession({json.dumps(s)});true"), self.ready(s))
        go(self.a)
        self.cmd(self.a, "echo 一二三", "一二三")
        self.p.wait(f"{info(self.a)}==='❯ echo 一二三'", "第二行是最近的命令")
        self.shot("twins")
        go(b)
        self.cmd(b, "cd repo", "")
        self.p.wait(f"{tabs}==='home,repo'&&{side(self.a)}.querySelector('.name').textContent==='home'", "不重名就不带了，别的标签也跟着变")
        self.p.js(f"panelOf({json.dumps(self.a)}).api.close();true")
        time.sleep(0.8)  # 等布局存好
        self.open()
        self.p.wait(f"{info(self.a)}==='❯ echo 一二三 · 后台'", "没打开的也看得到")
        self.p.js("setPrefs({sideInfo:'folder'});true")
        self.p.wait(f"{info(self.a)}?.includes('/home')&&!{info(self.a)}?.includes('echo')", "也可以显示文件夹")
        self.p.js("setPrefs({sideInfo:'command'});true")
        self.ready(b)

    def t31_download(self):
        got = self.tmp / "downloads"
        self.p.cdp("Browser.setDownloadBehavior", behavior="allow", downloadPath=str(got))
        (self.home / "取/里").mkdir(parents=True)
        (self.home / "取/数据 1.csv").write_text("a,b\n" * 1000)
        self.p.js("setFiles(true);setRoot(place.cwd.replace(/\\/repo$/,''));true")
        path = self.home / "取/数据 1.csv"
        self.click_node(self.home / "取")
        self.p.wait(f"!!{self.node(path)}", "文件")
        self.p.js(f"showNodeMenu({json.dumps(str(path))},false,900,200);true")
        self.p.click("#row-menu [data-menu=download]")
        self.until(lambda: (got / "数据 1.csv").exists() and (got / "数据 1.csv").read_text() == path.read_text(), "存到了电脑上")
        self.p.js(f"showNodeMenu({json.dumps(str(self.home / '取'))},true,900,200);true")
        self.p.click("#row-menu [data-menu=download]")
        self.until(lambda: (got / "取.tar.gz").exists() and subprocess.run(["tar", "-tzf", got / "取.tar.gz"], capture_output=True, text=True).returncode == 0, "文件夹打成一个包")
        assert not self.p.js("document.querySelector('#toast').innerText.includes('下载不了')")
        self.p.js(f"download({json.dumps(str(self.home / '没有'))});true")
        self.p.wait("document.querySelector('#toast').innerText.includes('下载不了')", "没成要说")
        assert self.p.js("location.pathname") == "/" and self.p.js("window.webterm.views.size") > 0, "页面没被带走"
        self.click_node(path)
        self.p.wait("[...document.querySelectorAll('#peek header button')].some(b=>b.textContent==='下载')", "看文件时也能下载")
        self.p.js("closeFile()")

    def t33_monitor(self):
        self.p.wait("document.querySelectorAll('#gauge .cell').length>=2&&/CPU\\d+%/.test(document.querySelector('#gauge').textContent)", "侧栏底下的小数字")
        self.p.click("#gauge")
        self.p.wait("dock.activePanel.id==='monitor'&&/%$/.test(document.querySelector('.monitor [data-stat=cpu] strong')?.textContent)", "监控打开了")
        self.p.wait("document.querySelectorAll('.monitor table tbody tr').length>=12", "进程表")
        assert self.p.js("document.title") == "系统监控 — WebTerm"
        ts = self.p.js("dock.activePanel.view.content.now.ts")
        self.p.wait(f"dock.activePanel.view.content.now.ts>{ts}+1.5", "自己在刷新")
        # 按内存排
        self.p.click(".monitor [data-sort=mb]")
        assert self.p.js("(v=>{const t=v.now.top;return Math.max(...t.map(p=>p.mb))===t.find(p=>String(p.pid)===v.processes.querySelector('tbody tr td:last-child').textContent).mb})(dock.activePanel.view.content)")
        # 指着曲线看那一刻的数
        x, y, w, h = self.p.rect(".monitor [data-stat=cpu] .plot")
        self.p.mouse("mouseMoved", x + w - 3, y + h / 2)
        self.p.wait("/%.*\\d\\d:\\d\\d/s.test(document.querySelector('.monitor [data-stat=cpu] .tip:not([hidden])')?.textContent)", "提示")
        time.sleep(0.3)
        self.shot("monitor")
        self.p.mouse("mouseMoved", 5, 5)
        # 对着它，终端的动作不能出错
        self.p.js("window.bad=[];window.addEventListener('error',e=>bad.push(e.message));window.addEventListener('unhandledrejection',e=>bad.push(String(e.reason)));true")
        self.p.js("for(const a of ['rename','find','raw','clear','next'])ACTIONS[a]();openMonitor();insert(['/tmp']);setPrefs({theme:'night'});true")
        time.sleep(0.5)
        self.shot("monitor-night")
        self.p.js("setPrefs({theme:'light'});true")
        assert self.p.js("bad.join()+document.querySelectorAll('input.rename,.find').length") == "0"
        # 和终端并排，窄了就收起几列；刷新页面还在
        self.p.js("ACTIONS.columns();true")
        self.p.wait("dock.groups.length===2", "并排")
        time.sleep(1.2)
        self.shot("monitor-beside")
        self.open()
        self.p.wait("!!document.querySelector('.monitor [data-stat=cpu] strong')?.textContent&&webterm.views.size===1", "刷新后还在")
        # 看不见就不要数据
        self.p.js("ACTIONS.tabs();dock.panels.find(p=>p.id!=='monitor').api.setActive();true")
        time.sleep(1.2)
        ts = self.p.js("dock.getPanel('monitor').view.content.now.ts")
        time.sleep(2.2)
        assert self.p.js("dock.getPanel('monitor').view.content.now.ts") == ts, "盖住了还在要"
        # 关掉它，终端不受影响
        self.p.js("closeTab('monitor');true")
        self.p.wait("!dock.getPanel('monitor')&&!document.querySelector('.monitor')", "关掉")
        assert self.p.js("sessions.length") == 1 and self.p.js("document.querySelector('#toast').hidden")

    def t34_monitor_settings(self):
        self.p.js("prefs.lang='en';savePrefs();openMonitor();true")
        time.sleep(0.8)
        self.open()
        self.p.wait("/Up .*min|Up .*h/.test(document.querySelector('.monitor header p')?.textContent)", "英文")
        time.sleep(0.5)
        text = self.p.js("document.querySelector('.monitor').innerText.replace(/^.*\\/.*$/gm,'')")
        assert not any("\u4e00" <= c <= "\u9fff" for c in text), text
        self.shot("monitor-en")
        self.p.js("setPrefs({sideLoad:false});showGauge();true")
        self.p.wait("document.querySelector('#gauge').textContent==='System monitor'", "不显示数字，入口还在")
        self.p.js("setRail(true);true")
        assert self.p.js("document.querySelector('#gauge .icon').getClientRects().length") == 1
        self.p.cdp("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=1, mobile=True)
        time.sleep(1)
        assert self.p.js("document.querySelector('.monitor').scrollWidth<=innerWidth&&document.querySelector('#keys').hidden")
        self.shot("monitor-phone")

    def t35_edit_file(self):
        f = self.home / "repo/run.py"
        f.write_text("def go():\n    return 1\n")
        body = "document.querySelector('#peek .editor textarea')"
        self.p.js(f"setFiles(true);activeView().run('cd {self.home}/repo');true")
        self.click_node(f)
        self.p.click("#peek .edit")
        self.p.wait(f"document.activeElement==={body}", "光标进了编辑器")
        # 回车和上一行对齐，Tab 补缩进，Ctrl+Z 能退
        self.p.js(f"{body}.setSelectionRange(22,22);true")
        self.p.key("Enter")
        self.p.text("x = '中文'")
        assert self.p.js(f"{body}.value") == "def go():\n    return 1\n    x = '中文'\n", self.p.js(f"{body}.value")
        assert self.p.js("document.querySelector('#peek header b').textContent") == "● run.py"
        self.shot("edit-file")
        self.p.key("s", 2)
        self.p.wait("document.querySelector('#peek header b').textContent==='run.py'", "存好了")
        assert f.read_text() == "def go():\n    return 1\n    x = '中文'\n"
        # 输入框和内容一样大，行号对得上
        assert self.p.js(f"(t=>t.scrollHeight<=t.clientHeight+1&&t.scrollWidth<=t.clientWidth+1)({body})")
        # 没存就走：先问
        self.p.text("# 还没存\n")
        self.p.key("Escape")
        self.p.click("dialog.ask button[value=cancel]")
        assert self.p.js(f"!!{body}")
        self.p.js("setFiles(false);true")
        self.p.click("dialog.ask button[value=cancel]")
        assert self.p.js("!files.hidden&&dirty()")
        # 别处也改了：不悄悄盖掉
        f.write_text("别人改的\n")
        self.p.js("saveDraft();true")
        self.p.wait("document.querySelector('dialog.ask h2')?.textContent.includes('在别处改过了')", "问怎么办")
        assert f.read_text() == "别人改的\n"
        self.p.click("dialog.ask button[value=mine]")
        self.p.wait("!dirty()", "盖掉了")
        assert "还没存" in f.read_text()
        self.p.click("#peek .done")
        self.p.wait("document.querySelector('#peek pre.text')?.textContent.includes('还没存')", "回到只看")
        # 改不了的没有按钮
        (self.home / "repo/ro.txt").write_text("x")
        (self.home / "repo/ro.txt").chmod(0o444)
        self.p.js("loadFiles();true")
        self.click_node(self.home / "repo/ro.txt")
        self.p.wait("document.querySelector('#peek header b')?.textContent==='ro.txt'", "打开只读的")
        assert not self.p.js("!!document.querySelector('#peek .edit')")
        self.p.js("setFiles(false);true")
        assert self.p.js("files.hidden&&peek.hidden")
        time.sleep(0.4)  # 等分屏挪到位

    def t36_snippets(self):
        name = self.p.js("dock.activePanel.view.content.name")
        self.ready(name)
        items = "[...document.querySelectorAll('#row-menu button')].map(b=>b.firstChild.textContent).join('|')"
        self.p.click(".group-actions .star")
        self.p.wait(f"!document.querySelector('#row-menu').hidden&&{items}==='还没有常用命令，加一条…'", "空的菜单")
        self.p.js("closeRowMenu();activeView().run('echo 常用');true")
        self.p.wait(f"{last(name)}?.dataset.state==='ok'&&{last(name)}.querySelector('.command').textContent==='echo 常用'", "跑一条")
        self.p.js(f"{last(name)}.querySelector('.keep').click();true")
        self.p.wait("document.querySelector('#toast').textContent.includes('存进常用命令了')", "从卡片存")
        self.p.js("addSnippet('echo 常用');true")
        self.p.wait("document.querySelector('#toast').textContent.includes('已经有它了')", "不存两份")
        self.p.js("openSettings('snippets');true")
        self.p.wait("document.querySelectorAll('.snippet-row').length===1", "设置里有")
        self.p.click("#add-snippet")
        self.p.js("(n=>{n.value='for i in 1 2; do\\n  echo $i\\ndone';n.dispatchEvent(new Event('change'))})(document.activeElement);true")
        self.p.js("(n=>{n.value='循环';n.dispatchEvent(new Event('change'))})([...document.querySelectorAll('.snippet-row input')].at(-1));true")
        self.p.js("document.activeElement.blur();true")
        file = self.tmp / "state/snippets.json"
        self.p.wait("snippets.length===2&&snippets[1].command.includes('done')", "填好了")
        time.sleep(0.4)
        assert json.loads(file.read_text())["items"][1] == {"name": "循环", "command": "for i in 1 2; do\n  echo $i\ndone"}, file.read_text()
        self.shot("snippets-settings")
        self.p.click(".snippet-row:last-of-type button[title=往上挪]")
        self.p.wait("document.querySelector('.snippet-row input').value==='循环'", "挪上去")
        self.p.js("settingsDialog.close();true")
        time.sleep(0.4)
        # 选一条：只填进去，不运行
        count = self.p.js(f"{view(name)}.cards.length")
        self.p.key("k", 1)
        self.p.wait(f"{items}==='循环|echo 常用|管理常用命令…'", "菜单")
        self.shot("snippets-menu")
        self.p.key("Enter")
        self.p.wait(f"{view(name)}.composer.input.value.startsWith('for i in')", "填进输入框")
        time.sleep(0.3)
        assert self.p.js(f"{view(name)}.cards.length") == count, "自己跑起来了"
        self.p.key("Enter")
        self.p.wait(f"{last(name)}.innerText.includes('1\\n2')", "多行的也能跑")
        # 终端很窄的时候，按钮也不能挤到框外面
        self.p.js(f"{view(name)}.run('sleep 60');true")
        self.p.wait(f"{last(name)}.dataset.state==='running'", "在跑")
        assert self.p.js(f"(c=>{{c.style.width='300px';const i=c.querySelector('.info');return i.scrollWidth<=i.clientWidth}})({view(name)}.composer.element)")
        self.p.js(f"{view(name)}.composer.element.style.width='';{view(name)}.send('\\x03');true")

    def t37_load_alert(self):
        self.p.js("""window.load={cpu:5,mem:50,gpu:90,vram:96,disk:80,stopped:null};window.asked=[];window.realFetch??=fetch;
            window.fetch=(url,...rest)=>String(url).startsWith('/api/load')?(asked.push(url),Promise.resolve(new Response(JSON.stringify(load)))):realFetch(url,...rest);
            window.said=[];const real=toast;toast=(m,...r)=>{said.push(m);real(m,...r)};showGauge();true""")
        self.p.wait("said.join()==='显存快满了：已经用到 96%'", "提醒显存")
        self.p.js("showGauge().then(()=>showGauge()).then(()=>{load.vram=92;return showGauge()}).then(()=>{load.vram=97;return showGauge()});true")
        time.sleep(0.4)
        assert self.p.js("said.length") == 1, "来回晃不重复说"
        self.p.js("load.vram=40;showGauge().then(()=>{load.vram=99;return showGauge()});true")
        self.p.wait("said.length===2", "降下来再满，再说一次")
        self.p.js("load.stopped={at:Date.now()/1000-200,seconds:7200,held:true};showGauge();true")
        self.p.wait("said.length===3&&/^显卡停下来了：忙了 .*还占着显存/.test(said[2])", "显卡停了")
        self.p.js("showGauge();setPrefs({notify:false});load.mem=99;showGauge();true")
        time.sleep(0.4)
        assert self.p.js("said.length") == 3
        # 没在看：每四次才问一次，而且不为它多采
        self.p.js("prefs.notify=true;asked=[];turn=0;Object.defineProperty(document,'hidden',{get:()=>true,configurable:true});for(let i=0;i<8;i++)showGauge();true")
        time.sleep(0.3)
        assert self.p.js("asked.join()") == "/api/load?idle,/api/load?idle"
        self.p.js("asked=[];prefs.fullAlert=prefs.gpuAlert=false;for(let i=0;i<8;i++)showGauge();true")
        assert self.p.js("asked.length") == 0
        self.p.js("delete document.hidden;window.fetch=realFetch;true")

    def t38_reboot(self):
        """两份 tmux 都没了，换了一次开机：终端自己回来，以前的输出还在。"""
        name = self.new()
        self.p.js(f"{view(name)}.run('echo 重启之前');true")
        self.p.wait(f"{last(name)}?.dataset.state==='ok'", "跑一条")
        self.p.js(f"{view(name)}.run('sleep 5000');true")
        tmux("new-session", "-d", "-s", "mine", sock=OUT)
        tmux("send-keys", "-t", "mine", "sleep 6000", "Enter", sock=OUT)
        memory = self.tmp / "state/terminals.json"
        end = time.time() + 30
        while not (memory.exists() and "sleep 5000" in memory.read_text() and "sleep 6000" in memory.read_text()):
            assert time.time() < end, "没记下来"
            time.sleep(0.3)
        self.stop_server()
        for sock in (SOCK, OUT):
            tmux("kill-server", sock=sock)
        memory.write_text(json.dumps({**json.loads(memory.read_text()), "boot": "上一次"}))
        self.start_server()
        self.open()
        self.p.wait(f"{view(name)}?.state==='open'&&{view(name)}.live&&{view(name)}.mode==='idle'", "自己接上了", 15)
        text = self.p.js(f"{view(name)}.stage.innerText")
        assert "重启之前" in text and "电脑重启，中断了" in text and "电脑重启过，上面是之前的" in text, text
        self.p.wait(f"{side(name)}.querySelector('.info').textContent==='重启前在跑 sleep'", "侧栏上说一声")
        self.p.wait(f"{side('tmux:mine')}?.querySelector('.info').textContent.startsWith('重启前在跑 sleep')", "tmux 里的也说")
        self.shot("reboot")
        self.p.js(f"{view(name)}.run('echo 又能用了');true")
        self.p.wait(f"{last(name)}?.dataset.state==='ok'&&{last(name)}.innerText.includes('又能用了')", "接着用")
        end = time.time() + 20
        while not tmux("capture-pane", "-p", "-t", "mine", sock=OUT).strip().endswith("sleep 6000"):
            assert time.time() < end, "命令没有打上去"
            time.sleep(0.3)

    def t39_login(self):
        """从机器的 IP 进来：先输密码，再看到终端。"""
        sys.path.insert(0, str(ROOT))
        import login
        address, port = login.addresses()[0], free_port()
        args = [sys.executable, str(ROOT / "server.py"), "--port", str(port), "--tmux-socket", SOCK + "-login", "--outside-socket", OUT, "--state-dir", str(self.tmp / "login"), "--lan", "--login", "password"]
        said = subprocess.run([*args, "--check"], capture_output=True, text=True, env={**os.environ, "LC_ALL": "C.UTF-8"}).stdout
        password = said.split("Password: ")[1].split()[0]
        srv = subprocess.Popen(args, cwd=self.home, stdout=subprocess.DEVNULL)
        try:
            self.p.cdp("Security.setIgnoreCertificateErrors", ignore=True)
            time.sleep(1)
            self.p.cdp("Page.navigate", url=f"http://{address}:{port}/")  # 就像人那样直接敲 IP:端口
            self.p.wait("location.pathname==='/login'&&document.activeElement?.id==='password'", "登录页")
            self.p.text("wrong")
            self.p.key("Enter")
            self.p.wait("document.querySelector('#wrong').textContent==='密码不对'&&!document.querySelector('button').disabled", "说密码不对")
            self.shot("login")
            self.p.text(password)  # 错了以后是全选着的，直接重打
            self.p.key("Enter")
            self.p.wait("location.protocol==='https:'&&location.pathname==='/'&&!!window.webterm&&webterm.views.size===1&&[...webterm.views.values()][0].state==='open'", "进来了，终端连上", 12)
        finally:
            srv.terminate()
            srv.wait(8)
            tmux("kill-server", sock=SOCK + "-login")

    def t40_notes(self):
        """写、填进终端、整理、删了又找回来。"""
        name = self.p.js("dock.activePanel.view.content.name")
        self.ready(name)
        self.p.js("window.said=[];const real=toast;toast=(m,...r)=>{said.push(m);real(m,...r)};true")
        folder = self.tmp / "state/notes"
        saved = lambda: [json.loads(f.read_text()) for f in folder.glob("*.json")]
        def until(ok, why):
            end = time.time() + 6
            while not ok():
                assert time.time() < end, f"{why}：{saved()}"
                time.sleep(0.1)
        titles = "[...document.querySelectorAll('.notes .note b')].map(b=>b.textContent).join('|')"
        self.p.click("#new-note")
        self.p.wait("dock.groups.length===2&&document.activeElement.matches('.notes textarea')", "停在终端右边，能直接打字")
        assert not folder.exists(), "还没写字就存了"
        self.p.text("部署")
        self.p.key("Enter")
        self.p.text("echo 一号")
        self.p.key("Enter")
        self.p.text("echo 二号")
        until(lambda: [n["text"] for n in saved()] == ["部署\necho 一号\necho 二号"], "没存上")
        assert self.p.js(titles) == "部署"
        self.shot("notes")
        # 光标在哪一行就填哪一行，不会自己跑
        cards = self.p.js(f"{view(name)}.cards.length")
        self.p.click(".notes .fill")
        self.p.wait(f"{view(name)}.composer.input.value==='echo 二号'&&document.activeElement==={view(name)}.composer.input", "填进去")
        time.sleep(0.3)
        assert self.p.js(f"{view(name)}.cards.length") == cards, "自己跑起来了"
        self.p.key("Enter")
        self.p.wait(f"{last(name)}?.innerText.includes('二号')&&{last(name)}.dataset.state==='ok'", "回车才跑")
        self.p.key("j", 1)
        self.p.wait("document.activeElement.matches('.notes textarea')", "Alt+J 回到白板")
        self.p.js("(i=>i.setSelectionRange(3,i.value.length))(notesView.input);true")
        self.p.wait("document.querySelector('.fill').textContent.startsWith('把选中的填进')", "说清楚填什么")
        self.p.key("Enter", 2)
        self.p.wait(f"{view(name)}.composer.input.value==='echo 一号\\necho 二号'", "选中的几行")
        self.p.js(f"{view(name)}.composer.set('');true")
        # 有程序在跑，就像粘贴一样给它
        self.p.js(f"{view(name)}.run('cat');true")
        self.p.wait(f"{view(name)}.mode==='stream'", "cat 在跑")
        self.p.js("openNotes();notesView.input.setSelectionRange(4,4);notesView.fill();true")
        self.p.wait(f"{last(name)}.innerText.includes('echo 一号')", "给了程序")
        self.p.js(f"{view(name)}.send('\x03');true")
        # 多几条：没写字的不留，置顶的在前，搜得到
        self.p.click("#new-note")
        self.p.click("#new-note")
        self.p.wait("notes.size===2", "空白的只有一条")
        self.p.text("买菜")
        self.p.wait(f"{titles}==='买菜|部署'", "新的在前")
        self.p.click(".notes .note:nth-child(2)")
        self.p.wait("notesView.input.value.startsWith('部署')", "换一条")
        self.p.click(".notes .tools button")
        self.p.wait(f"{titles}==='部署|买菜'", "置顶")
        self.p.js("(q=>{q.value='买';q.oninput()})(notesView.query);true")
        self.p.wait(f"{titles}==='买菜'", "搜索")
        self.p.js("(q=>{q.value='';q.oninput()})(notesView.query);true")
        # 文件夹
        self.p.js("notesView.showMove(notesView.note,300,200);true")
        self.p.js("document.querySelector('#row-menu [data-menu=new]').click();true")
        self.p.text("服务器")
        self.p.key("Enter")
        until(lambda: sorted(n["folder"] for n in saved()) == ["", "服务器"], "没移进去")
        self.p.click(".notes .where")
        self.p.wait("[...document.querySelectorAll('#row-menu button')].map(b=>b.textContent).join('|')==='全部白板2|服务器1|最近删除0|新文件夹…'", "文件夹菜单")
        self.shot("notes-folders")
        self.p.js("document.querySelector('#row-menu [data-menu=folder]').click();true")
        self.p.wait(f"{titles}==='部署'&&document.querySelector('.notes .where').textContent==='服务器'", "只看这个文件夹")
        self.p.js("notesView.showFolders(0,0);document.querySelector('#row-menu [data-menu=dissolve]').click();true")
        self.p.wait(f"{titles}==='部署|买菜'", "去掉文件夹，里面的留着")
        # 删掉，撤销，再删，从最近删除里恢复，彻底删除
        self.p.click(".notes .tools button[title=删除]")
        self.p.wait(f"{titles}==='买菜'&&notesView.input.value==='买菜'", "删掉以后看下一条")
        self.p.click("#toast button")
        self.p.wait(f"{titles}==='部署|买菜'&&notesView.input.value.startsWith('部署')", "撤销")
        self.p.click(".notes .tools button[title=删除]")
        until(lambda: sum(bool(n["deleted"]) for n in saved()) == 1, "没记下删除")
        self.p.js("notesView.showFolders(0,0);document.querySelector('#row-menu [data-menu=deleted]').click();true")
        self.p.wait(f"{titles}==='部署'&&notesView.input.readOnly", "在最近删除里")
        self.p.js("notesView.restore(notesView.note);true")
        self.p.wait("document.querySelector('.notes .list').textContent.startsWith('这里是空的')", "恢复")
        self.p.js("notesView.folder='';notesView.open([...notes.values()].find(n=>n.text==='买菜'));notesView.remove(notesView.note);true")
        until(lambda: sum(bool(n["deleted"]) for n in saved()) == 1, "没记下删除")
        self.p.js("notesView.purge([...notes.values()].filter(n=>n.deleted));true")
        self.p.wait("!!document.querySelector('dialog.ask')", "先问")
        self.p.click("dialog.ask button[value=end]")
        until(lambda: [n["text"][:2] for n in saved()] == ["部署"], "没彻底删掉")
        # 关掉标签不问、不结束什么；搜索键去的是白板自己的搜索
        self.p.js("openNotes();ACTIONS.find();true")
        self.p.wait("document.activeElement===notesView.query", "搜索键")
        self.p.js("closeTab('notes');true")
        self.p.wait("!notesView&&dock.panels.length===1&&!document.querySelector('dialog[open]')", "关掉")
        self.p.key("j", 1)
        self.p.wait("notesView?.input.value.startsWith('部署')&&document.activeElement===notesView.input", "再打开，还在，能接着写")

    def t41_notes_shared(self):
        """两台设备改同一条，网断了，刷新，窄的时候。"""
        self.p.js("notesView||openNotes();true")
        self.p.wait("!!notesView?.note?.rev&&!notesView.note.dirty", "有一条存好的")
        there = """(async change=>{const {notes:l}=await(await fetch('/api/notes')).json();const n=l.find(n=>n.id===notesView.note.id);
            const r=await fetch('/api/notes/'+n.id,{method:'PUT',body:JSON.stringify({...n,deleted:!!n.deleted,text:change(n.text)})});return r.status})"""
        assert self.p.js(there + "(t=>'别处写的')") == 200
        self.p.js("notesView.load();true")
        self.p.wait("notesView.input.value==='别处写的'&&notes.size===1", "跟上别的设备")
        assert self.p.js(there + "(t=>t+'，又改')") == 200
        self.p.js("openNotes();true")
        self.p.wait("document.activeElement===notesView.input", "能打字")
        self.p.text("我写的")
        self.p.wait("notes.size===2&&[...notes.values()].every(n=>!n.dirty&&!n.saving)&&notesView.input.value.includes('我写的')", "两份都在")
        got = json.loads(self.p.js("fetch('/api/notes').then(r=>r.text())"))["notes"]
        assert len(got) == 2 and "别处写的，又改" in [n["text"] for n in got] and any("我写的" in n["text"] for n in got), got
        # 断线：说一声，连上以后自己补存
        self.p.js("window.realFetch=fetch;window.fetch=()=>Promise.reject(new Error('断了'));true")
        self.p.text("断线时写的")
        self.p.wait("document.querySelector('.notes .about.failed')?.textContent.startsWith('还没存上')", "说没存上")
        self.p.js("window.fetch=realFetch;true")
        self.p.wait("!notesView.note.dirty&&!document.querySelector('.notes .about.failed')", "补存", 9)
        text = self.p.js("notesView.input.value")
        assert "断线时写的" in text
        # 刚打完就刷新，不丢，还停在这一条
        self.p.text("最后几个字")
        time.sleep(0.05)
        self.p.js("saveTimer??=setTimeout(saveLayout,400);true")
        time.sleep(0.5)
        self.p.text("！")
        self.open()
        self.p.wait("notesView?.input.value.includes('最后几个字！')", "刷新以后还在")
        # 窄的时候一次看一个
        self.p.js("dock.getPanel('notes').group.api.setSize({width:360});true")
        shown = "['.side','.page'].filter(s=>document.querySelector('.notes '+s).checkVisibility()).join()"
        self.p.wait(f"{shown}==='.page'", "接着看刚才那条")
        self.p.click(".notes .back")
        self.p.wait(f"{shown}==='.side'", "只看列表")
        self.p.click(".notes .note")
        self.p.wait(f"{shown}==='.page'", "点开看正文")
        self.shot("notes-narrow")
        self.p.click(".notes .back")
        self.p.wait(f"{shown}==='.side'", "回到列表")

    def t43_help(self):
        self.p.click("#help-btn")
        self.p.wait("document.querySelector('#settings').open&&document.querySelector('#settings h3').textContent==='帮助'", "问号打开帮助")
        text = self.p.js("document.querySelector('#settings section').innerText")
        assert f"http://webterm:{self.port}" in text and "Alt + J" in text and "同一个网络" in text, text
        assert self.p.js("[...document.querySelectorAll('#settings .links a')].map(a=>a.href).join()").startswith("https://github.com/billzhao1030/WebTerm/blob/main/docs/guide.zh-CN.md,")
        self.shot("help")
        self.p.key("Escape")
        self.p.click("#settings-btn")
        self.p.wait("document.querySelector('#settings h3').textContent==='外观'", "齿轮还是打开设置")
        self.p.js("settingsDialog.close();true")

    def t44_pane_buttons(self):
        """自己 tmux 里加一格、关掉一格、等分，按钮和快捷键都行。"""
        tmux("new-session", "-d", "-s", "even", "-x", "150", "-y", "40", "bash --norc", sock=OUT)
        name = "tmux:even"
        self.p.wait(f"!!{side(name)}", "侧栏里有", 8)
        mine = self.new()
        buttons = "dock.activeGroup.element.querySelector('.tmux-actions')"
        self.p.wait(f"{buttons}.hidden", "自己的终端没有这三个按钮")
        self.p.js("changePanes('add');true")
        self.p.wait("document.querySelector('#toast').innerText.includes('接上你自己的一个 tmux')", "说清楚要先接上")
        self.p.js(f"openSession('{name}');true")
        self.p.wait(state_is(name, "open"), "接上")
        self.p.wait(f"!{buttons}.hidden", "接上以后才有")
        wide = lambda: [int(n) for n in tmux("list-panes", "-t", "even", "-F", "#{pane_width}", sock=OUT).split()]
        def until(ok, why):
            end = time.time() + 5
            while not ok():
                assert time.time() < end, f"{why}：{wide()}"
                time.sleep(0.05)
        fair = lambda n: len(wide()) == n and max(wide()) - min(wide()) <= 1
        press = lambda n: self.p.click(f"[data-e2e=panes] button:nth-of-type({n})")
        self.p.js(f"{buttons}.dataset.e2e='panes';true")
        press(1)
        until(lambda: fair(2), "两格")
        self.p.js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{code:'KeyD',key:'D',altKey:true,shiftKey:true,bubbles:true}));true")
        until(lambda: fair(3), "快捷键，三格")
        self.shot("pane-buttons")
        tmux("resize-pane", "-t", "even:.0", "-x", "20", sock=OUT)
        press(3)
        until(lambda: fair(3), "等分")
        assert self.p.js(f"document.activeElement==={view(name)}.term.textarea"), "点完接着打字"
        # 停在提示符上的直接关，在跑东西的先问
        press(2)
        until(lambda: fair(2), "关掉一格")
        tmux("send-keys", "-t", "even", "sleep 4321", "Enter", sock=OUT)
        until(lambda: tmux("display-message", "-p", "-t", "even", "#{pane_current_command}", sock=OUT).strip() == "sleep", "在跑")
        press(2)
        self.p.wait("document.querySelector('dialog.ask[open] h2')?.textContent==='「sleep」还在跑'", "先问")
        self.shot("pane-ask")
        self.p.key("Enter")  # 焦点在「取消」上
        self.p.wait("!document.querySelector('dialog.ask')", "取消")
        time.sleep(0.2)
        assert len(wide()) == 2
        press(2)
        self.p.wait("!!document.querySelector('dialog.ask[open]')", "再问")
        self.p.click("dialog.ask button[value=end]")
        until(lambda: len(wide()) == 1, "关了")
        # 最后一格就是整个会话
        time.sleep(0.3)
        press(2)
        self.p.wait("document.querySelector('dialog.ask[open] h2')?.textContent==='删除 tmux 会话「even」？'", "说清楚会话会没")
        self.p.click("dialog.ask button[value=cancel]")
        self.p.wait("!document.querySelector('dialog.ask')", "取消")
        assert len(wide()) == 1
        # 换到别的标签，按钮跟着收起来
        self.p.js(f"openSession('{mine}');true")
        self.p.wait("dock.activeGroup.element.querySelector('.tmux-actions').hidden", "收起来")

    def t45_status_bar(self):
        """tmux 状态栏的皮肤和小动物：只在网页上盖一层，认不出来就让开。"""
        tmux("new-session", "-d", "-s", "工作", "-n", "claude", "-x", "150", "-y", "40", "bash --norc", sock=OUT)
        tmux("set", "-g", "mouse", "on", sock=OUT)
        tmux("new-window", "-d", "-t", "工作:", "-n", "看 日志", "bash --norc", sock=OUT)
        name = "tmux:工作"
        self.p.wait(f"!!{side(name)}", "侧栏里有", 8)
        self.p.js(f"openSession('{name}');true")
        self.p.wait(state_is(name, "open"), "接上")
        bar, pet = f"{view(name)}.bar.element", f"{view(name)}.bar.pet"
        assert self.p.js(f"{bar}.hidden"), "没选过就是原样"
        # 在设置里选
        self.p.js("openSettings('tmux');true")
        self.p.wait("!!document.querySelector('.bar-preview .window.current')", "有样子看")
        def flip(what):
            self.p.js(f"document.querySelector({json.dumps(f'#settings [data-set={what}]')}).scrollIntoView({{block:'center'}});true")
            self.p.click(f"#settings [data-set={what}]")
        flip("'bar=candy'")
        flip("'pet=cat'")
        self.p.wait("document.querySelector('.bar-preview .pet')?.dataset.pose==='run'", "预览里在跑")
        self.shot("skins-settings")
        # 自己配：颜色、花纹、显示什么，预览马上跟着变
        flip("'bar=custom'")
        flip("'pet=couple'")
        self.p.js("(n=>{n.value='#102030';n.dispatchEvent(new Event('change'))})(document.querySelector('#settings [data-set=barFrom]'));true")
        self.p.js("(n=>{n.value='#203040';n.dispatchEvent(new Event('change'))})(document.querySelector('#settings [data-set=barTo]'));true")
        self.p.wait("getComputedStyle(document.querySelector('.bar-preview .status-bar')).backgroundImage.includes('rgb(16, 32, 48)')", "预览换了底色")
        self.p.wait("getComputedStyle(document.querySelector('.bar-preview .session')??document.body).color==='rgb(251, 246, 255)'", "底色深，字就用浅的")
        flip("'barPattern=paws'")
        self.p.wait("document.querySelector('.bar-preview .status-bar').dataset.pattern==='paws'", "花纹")
        flip("barClock")
        self.p.wait("!!document.querySelector('.bar-preview .right')&&!document.querySelector('.bar-preview .right b')", "时间藏起来")
        self.p.js("setPrefs({barFrom:'#f9dfe0',barTo:'#f3d9c4'}).then(()=>renderSettings())")
        self.p.wait("document.querySelector('.bar-preview .pet')?.dataset.pose==='run'", "小熊和熊猫在跑")
        self.p.js("""Promise.all(Object.keys(DRAWN).map(async(kind)=>{const s=petSheet(kind,38);await s.ready;const i=new Image();i.src=s.url;await i.decode();
          if(i.width!==Math.round(s.width*devicePixelRatio)*s.count||i.height!==Math.round(38*devicePixelRatio))throw Error(kind+' 不是照屏幕的像素画的')})).then(()=>true)""")
        self.shot("skins-custom")
        # 跑得多快：滑块一动，预览里马上变
        pace = "(async()=>{const p=[...pets].find(p=>p.home.isConnected&&p.home.closest('.bar-preview'));p.x=p.from;p.way=1;const a=p.x;await new Promise(r=>setTimeout(r,900));return (p.x-a)*(p.way)})()"
        speeds = []
        for speed in ("0.4", "2"):
            self.p.js(f"(n=>{{n.value='{speed}';n.dispatchEvent(new Event('input'));n.dispatchEvent(new Event('change'))}})(document.querySelector('#settings [data-set=petSpeed]'));true")
            self.p.wait(f"prefs.petSpeed==={speed}&&[...pets].some(p=>p.home.isConnected&&p.home.closest('.bar-preview')&&p.element.dataset.pose==='run')", "速度改了")
            speeds.append(self.p.js(pace))
        assert speeds[1] > speeds[0] * 2.5, speeds
        self.p.js("setPrefs({petSpeed:1}).then(()=>renderSettings())")
        flip("barClock")
        flip("'bar=candy'")
        flip("'pet=cat'")
        self.p.key("Escape")
        words = f"[...{bar}.querySelectorAll('.window')].map(n=>n.className+':'+n.innerText.replace(/\\s+/g,' ')).join('|')"
        self.p.wait(f"!{bar}.hidden&&{words}==='window current:0 claude|window:1 看 日志'", "窗口都读出来了" + str(self.p.js(words)))
        assert self.p.js(f"{bar}.querySelector('.session').textContent") == "工作"
        assert re.fullmatch(r"\d\d:\d\d", self.p.js(f"{bar}.querySelector('.right b').textContent"))
        # 点窗口名还是换窗口，点完接着打字
        box = self.p.js(f"(r=>[r.x+r.width/2,r.bottom-2])({bar}.querySelectorAll('.window')[1].getBoundingClientRect())")
        self.p.mouse("mousePressed", *box, button="left", buttons=1, clickCount=1)
        self.p.mouse("mouseReleased", *box, button="left", clickCount=1)
        self.p.wait(f"{words}==='window:0 claude|window current:1 看 日志'", "换过去了")
        assert self.p.js(f"document.activeElement==={view(name)}.term.textarea")
        # 栏可以高一点：终端少几行，tmux 跟着变，点窗口名照样换
        rows = lambda: int(tmux("list-clients", "-t", "工作", "-F", "#{client_height}", sock=OUT) or 0)
        tall = {}
        for high in (0, 28):
            self.p.js(f"setPrefs({{barHeight:'{high}'}}).then(()=>true)")
            self.p.wait(f"!{bar}.hidden&&{view(name)}.element.style.getPropertyValue('--bar-bottom')==='{high + 7}px'", "高度改了")
            until = time.time() + 5
            while rows() != self.p.js(f"{view(name)}.term.rows"):
                assert time.time() < until, "tmux 的行数没跟上"
                time.sleep(0.05)
            self.p.wait(f"!{bar}.hidden&&Math.abs({bar}.offsetHeight-{high}-30)<10", "栏的高度跟上了")
            tall[high] = rows()
        assert tall[28] < tall[0], tall
        for i, now in ((0, "window current:0 claude|window:1 看 日志"), (1, "window:0 claude|window current:1 看 日志")):
            time.sleep(0.4)  # 隔得太近 tmux 会当成双击，不换窗口
            box = self.p.js(f"(r=>[r.x+r.width/2,r.y+3])({bar}.querySelectorAll('.window')[{i}].getBoundingClientRect())")
            self.p.mouse("mousePressed", *box, button="left", buttons=1, clickCount=1)
            self.p.mouse("mouseReleased", *box, button="left", clickCount=1)
            self.p.wait(f"{words}==='{now}'", "栏高了也能点")
        self.p.js("setPrefs({barHeight:'14'}).then(()=>true)")
        # Alt+Shift+数字按栏上的号换窗口，下一个还没有的号就新建；Alt+左右键挨个换；终端里收不到这些键
        META = 4
        def press(code, key, vk, mods=None):
            mods = mods or (ALT | SHIFT if code.startswith('Digit') else ALT)
            time.sleep(0.05)
            self.p.cdp("Input.dispatchKeyEvent", type="rawKeyDown", key=key, code=code, windowsVirtualKeyCode=vk, modifiers=mods)
            self.p.cdp("Input.dispatchKeyEvent", type="keyUp", key=key, code=code, windowsVirtualKeyCode=vk, modifiers=mods)
        at = lambda n, why: self.p.wait(f"!{bar}.hidden&&{bar}.querySelector('.window.current i')?.textContent==='{n}'", why)
        for n in (0, 1, 2, 0):
            press(f"Digit{n}", str(n), 48 + n)
            at(n, f"Alt+Shift+{n}")
        assert self.p.js(f"{bar}.querySelectorAll('.window').length") == 3, "2 号是新建的"
        press("ArrowRight", "ArrowRight", 39); at(1, "Alt+右")
        press("ArrowLeft", "ArrowLeft", 37); at(0, "Alt+左")
        press("ArrowLeft", "ArrowLeft", 37); at(2, "到头了就绕回去")
        # Mac 上是 ⌘ 加左右键
        for platform, left, right, mods in (("MacIntel", "⌘←", "⌘→", META), ("Linux x86_64", "Alt + ←", "Alt + →", ALT)):
            self.p.cdp("Emulation.setUserAgentOverride", userAgent=self.p.js("navigator.userAgent"), platform=platform)
            self.open()
            self.p.wait(f"!!{side(name)}", "侧栏里有", 8)
            self.p.js(f"openSession('{name}');true")
            self.p.wait(state_is(name, "open"), "接回来", 8)
            self.p.wait(f"!{bar}.hidden&&!!tmuxInFront()", "在前面")
            assert self.p.js("[chordLabel(keyFor('previousWindow')),chordLabel(keyFor('nextWindow'))]") == [left, right], platform
            press("ArrowLeft", "ArrowLeft", 37, mods); at(1, left)
            press("ArrowRight", "ArrowRight", 39, mods); at(2, right)
        press("Digit8", "8", 56)
        self.p.wait("document.querySelector('#toast')?.innerText.includes('下一个是 3 号')", "隔着空号的不新建")
        assert len(tmux("list-windows", "-t", "工作", sock=OUT).split("\n")) == 4, "没有多出来"
        self.p.click(".status-bar:not([hidden]) .add"); at(3, "加号")
        tmux("kill-window", "-t", "工作:3", sock=OUT); tmux("kill-window", "-t", "工作:2", sock=OUT)
        press("Digit1", "1", 49); at(1, "回到 1 号")
        self.p.wait(f"{bar}.querySelectorAll('.window').length===2", "关掉了")
        # 缝：栏的上边比 tmux 那一行低一点，盖住的地方是终端的底色
        gap = self.p.js(f"(b=>{{const c={view(name)}.screen.querySelector('.xterm-screen').getBoundingClientRect(),r={view(name)}.term.rows;return b.getBoundingClientRect().top-(c.bottom-c.height/r)}})({bar})")
        assert 6 <= gap <= 8, gap
        # 皮肤铺到终端四周、整个网站，终端里面也染上，染多少能调
        look = "[getComputedStyle(document.querySelector('#side')).backgroundColor,getComputedStyle(document.querySelector('.term')).backgroundColor,getComputedStyle(document.querySelector('.term')).getPropertyValue('--term')]"
        looks = {}
        for wide in ("bar", "around", "all"):
            self.p.js(f"setPrefs({{bar:'bubu',barWide:'{wide}'}}).then(()=>true)")
            looks[wide] = self.p.js(look)
            self.shot(f"skin-wide-{wide}")
        pink = "rgb(251, 225, 226)"
        assert pink not in looks["bar"] and looks["around"][0] != pink and looks["around"][1] == pink and looks["all"][:2] == [pink, pink], looks
        assert looks["bar"][2] == "#ffffff" and looks["around"][2] == looks["all"][2] == "#fdedee", looks
        back = f"{view(name)}.term.options.theme.background"
        for deep, much, want in ((100, 60, "#fdedee"), (100, 0, "#ffffff"), (100, 100, "#fbe1e2"), (50, 100, "#f7ebed")):
            self.p.js(f"setPrefs({{barDeep:{deep},barInside:{much}}}).then(()=>true)")
            assert self.p.js(back) == want, (deep, much, self.p.js(back))
        self.p.js("setPrefs({barDeep:100,barInside:60}).then(()=>true)")
        # 标签在窗口顶和终端边框的正中间，和侧栏的名字在一条线上。每个标签有框，离上、下、左和别的标签都是 10 像素
        rect = lambda q: self.p.js(f"(r=>[r.left,r.top,r.right,r.bottom])(document.querySelector('{q}').getBoundingClientRect())")
        edge = f"(n=>n.getBoundingClientRect().top+parseFloat(getComputedStyle(n,'::before').top))({view(name)}.element)"
        for size, high in (("1", 52), ("1.9", 74), ("1.4", 56)):
            self.p.js(f"setPrefs({{topScale:'{size}'}}).then(()=>true)")
            self.p.wait(f"Math.abs({edge}-{high})<=1", f"栏高了，终端让到 {high}：" + str(self.p.js(edge)))
            for q in (".dv-active-group .dv-active-tab .tab", ".dv-active-group .star", ".brand", ".top-pets [data-pet=typeDudu]", ".top-pets [data-pet=nap]"):
                _, up, _, down = rect(q)
                assert abs((up + down) / 2 - high / 2) <= 1, (size, q, up, down)
            tall = self.p.js("document.querySelector('.top-pets [data-pet=typeDudu]').getBoundingClientRect().height")
            assert abs(tall - 33 * float(size)) <= 1, tall
        tabs = self.p.js("[...document.querySelectorAll('.dv-tab .tab')].map(n=>n.getBoundingClientRect()).map(r=>[r.left,r.top,r.right,r.bottom])")
        gaps = [tabs[0][0] - rect("#dock")[0], tabs[0][1], 56 - tabs[0][3]] + [b[0] - a[2] for a, b in zip(tabs, tabs[1:])]
        assert len(tabs) == 2 and all(abs(gap - 10) <= 1 for gap in gaps), gaps
        assert self.p.js("[...document.querySelectorAll('.dv-tab .tab')].every(n=>getComputedStyle(n).borderTopStyle==='solid'&&getComputedStyle(n).borderTopColor!==getComputedStyle(document.querySelector('#side')).backgroundColor)"), "看得见框"
        self.p.js("setPrefs({topPlaces:[]}).then(()=>true)")
        self.p.wait(f"Math.abs({edge}-52)<=1", "不放就不占地方")
        self.p.js("setPrefs({topPlaces:DEFAULTS.topPlaces}).then(()=>true)")
        # 分成上下两块，只有上面那块有
        self.p.js("ACTIONS.below();true")
        self.p.wait("document.querySelectorAll('.top-pets').length===2", "分成两块")
        self.p.wait("[...document.querySelectorAll('.dv-groupview')].map(g=>[g.querySelector('.dv-tabs-and-actions-container').offsetHeight,g.querySelector('.top-pets').children.length]).join('|')==='56,10|52,0'", "只有上面有")
        self.p.wait(f"Math.abs({edge}-56)<=1", "终端没盖住标签")
        self.shot("top-below")
        self.p.js("closeTab(dock.activePanel.id);true")
        self.p.wait("document.querySelectorAll('.top-pets').length===1", "合回来")
        self.p.js(f"openSession('{name}');true")
        # 最上面那一栏：都不动，你打字的时候电脑前的两只跟着敲，栏上那两只也是
        top = "document.querySelector('.dv-active-group .top-pets')"
        self.p.wait(f"[...{top}.querySelectorAll('img')].length===8&&[...{top}.querySelectorAll('img')].every(i=>i.naturalWidth)", "都画好了")
        hands = f"[...{top}.querySelectorAll('.typist')].map(n=>n.sheet.type.indexOf(Math.round(-parseFloat(n.style.backgroundPositionX)/n.sheet.width))).join('')"
        self.p.js(f"setPrefs({{pet:'couple'}}).then(()=>{view(name)}.term.focus())")
        self.p.wait(f"{hands}==='00'", "歇着")
        # 底下是两只在跑的话，打字时只出来一只敲。谁来敲、敲不敲都能设
        frame = f"Math.round(-parseFloat({pet}.element.style.backgroundPositionX)/{pet}.sheet.width)"
        def types(times=4):
            seen = set()
            for _ in range(times):
                time.sleep(0.09)
                self.p.key("x")
                self.p.wait("waiting===null", "字一出来手就动")
                seen.add(self.p.js(f"[{hands},{pet}.element.dataset.pose,{frame}].join()"))
            return seen
        # 手和字在同一次重画里动，不多画一遍屏幕
        self.p.js(f"window.order=[];{view(name)}.term.onRender(()=>order.push('字'));new MutationObserver(()=>order.push('手')).observe({pet}.element,{{attributes:true,attributeFilter:['style']}});true")
        self.p.key("x")
        self.p.wait("order.includes('手')", "动了")
        assert self.p.js("order[0]") == "字", self.p.js("order.join('')")
        assert types() == {"12,type,14", "21,type,15"}, "只有 Bubu 在敲"
        self.shot("skin-typing")
        self.p.wait(f"{hands}==='00'", "停手就歇着")
        self.p.wait(f"{pet}.element.dataset.pose!=='type'", "收起电脑")
        for who, frames in (("panda", {"17", "18"}), ("both", {"11", "12"})):
            self.p.js(f"setPrefs({{petTypist:'{who}'}}).then(()=>{view(name)}.term.focus())")
            assert {v.split(",")[2] for v in types()} == frames, who
        self.p.js(f"{pet}.typedAt=-Infinity;setPrefs({{petTypes:false,petTypist:'bear'}}).then(()=>{view(name)}.term.focus())")
        assert all(",type," not in v for v in types(2)), "关掉就不敲"
        self.p.js("setPrefs({petTypes:true}).then(()=>true)")
        tmux("send-keys", "-t", "工作", "C-u", sock=OUT)  # 刚才打的几个 x
        # 上面那栏：在设置里选要哪几只，在栏上拖着换位置
        self.p.js("openSettings('tmux');true")
        choice = lambda pet: f"document.querySelector('#settings [data-set=\"topPlaces={pet}\"]')"
        row = "prefs.topPlaces.map(p=>p[0]).join()"
        where = f"Object.fromEntries([...{top}.children].filter(n=>n.style.visibility!=='hidden').map(n=>[n.dataset.pet,n.offsetLeft+n.offsetWidth/2]))"
        spots = lambda: sorted(self.p.js(f"[...{top}.children].filter(n=>n.style.visibility!=='hidden').map(n=>[n.offsetLeft,n.offsetLeft+n.offsetWidth])"))
        apart = lambda least: all(b[0] - a[1] >= least for a, b in zip(spots(), spots()[1:]))
        self.p.js("setPrefs({topScale:'1'}).then(()=>true)")
        off_center = lambda: (spots()[0][0] + spots()[-1][1] - self.p.js(f"{top}.clientWidth")) / 2
        assert abs(off_center()) <= 1, off_center()
        for off in ("cookie", "nap"):
            self.p.js(f"{choice(off)}.click();true")
            self.p.wait(f"{choice(off)}.getAttribute('aria-pressed')==='false'", "拿掉了")
        self.p.js(f"{choice('cat')}.click();true")
        self.p.wait(f"{row}==='cat,scarf,kiss,typeBubu,typeDudu,bamboo,heart,tea,peek'", "选好了")
        assert abs(off_center()) <= 1 and apart(12), "拿掉、添上以后还在正中间"
        self.p.js(f"{choice('cat')}.scrollIntoView({{block:'center'}});true")
        self.shot("top-picker")
        self.p.key("Escape")
        def slide(pet, dx):
            x, y = self.p.js(f"(r=>[r.x+r.width/2,r.y+r.height/2])({top}.querySelector('[data-pet={pet}]').getBoundingClientRect())")
            self.p.mouse("mousePressed", x, y, button="left", buttons=1, clickCount=1)
            for part in (0.3, 0.7, 1):
                self.p.mouse("mouseMoved", x + dx * part, y, button="left", buttons=1)
            self.p.mouse("mouseReleased", x + dx, y, button="left", clickCount=1)
        before = self.p.js(where)
        slide("peek", 60)  # 拖到旁边空着的地方，别的不动
        moved = self.p.js(where)
        assert abs(moved["peek"] - before["peek"] - 60) <= 1 and all(abs(moved[pet] - before[pet]) <= 1 for pet in before if pet != "peek"), (before, moved)
        slide("kiss", 130)  # 拖到别的身上，挨着的让开，谁也不压着谁
        assert len(spots()) == 9 and apart(12), spots()
        self.p.wait(f"{row}.indexOf('typeDudu')<{row}.indexOf('kiss')", "换了位置")
        assert self.p.js("JSON.parse(localStorage.prefs).topPlaces.length") == 9
        assert self.p.js(f"document.activeElement==={view(name)}.term.textarea"), "拖完接着打字"
        self.shot("top-dragged")
        self.p.js("setPrefs({topScale:'1.4'}).then(()=>true)")
        slide("typeDudu", -3000)
        assert len(spots()) == 9 and apart(16), "拖到最左边，谁也没挤掉"
        assert self.p.js(f"{row}.split(',')[0]") == "typeDudu"
        # 以前存的位置是离右边多远，换过来只留下选了哪几只
        self.p.js("(p=>{delete p.topPlaces;p.topRow=[['typeDudu',0],['nap',300],['cat',13]];localStorage.prefs=JSON.stringify(p)})(JSON.parse(localStorage.prefs));true")
        self.open()
        assert self.p.js("JSON.stringify(prefs.topPlaces)") == '[["nap",null],["typeDudu",null],["cat",null]]'
        self.p.wait(f"!!{side(name)}", "侧栏里有", 8); self.p.js(f"openSession('{name}');true"); self.p.wait(state_is(name, "open"), "接回来", 8)
        self.p.wait(f"!{bar}.hidden", "栏也回来了")
        self.p.js("openSettings('tmux');true")
        tool = lambda text: f"[...document.querySelectorAll('#settings .pet-tools button')].find(b=>b.textContent==='{text}').click();true"
        self.p.js(tool("都不要")); self.p.wait(f"{top}.childElementCount===0", "都拿掉")
        self.p.js(tool("都放上")); self.p.wait(f"{top}.childElementCount===14", "都放上")
        self.p.js("setPrefs({topPlaces:DEFAULTS.topPlaces}).then(()=>true)")
        self.p.key("Escape")
        self.p.js(f"{view(name)}.term.focus();true")
        # 有输出就跑，停了就站住，久了睡觉，点一下会跳
        tmux("send-keys", "-t", "工作", "for i in $(seq 40); do echo $i; sleep 0.1; done", "Enter", sock=OUT)
        self.p.wait(f"{pet}.element.dataset.pose==='run'", "跑起来")
        x = self.p.js(f"{pet}.x")
        self.p.wait(f"Math.abs({pet}.x-{x})>20", "挪了地方")
        for skin in ("candy", "page", "night", "meadow", "plain"):
            self.p.js(f"setPrefs({{bar:'{skin}'}}).then(()=>true)")
            self.shot(f"skin-{skin}")
        self.p.js("setPrefs({bar:'meadow',pet:'shiba'}).then(()=>true)")
        self.p.wait(f"{pet}.element.dataset.pose==='stand'", "站住", 8)
        assert self.p.js(f"(()=>{{const p={pet};p.busyUntil=p.hopUntil=p.typedAt=-Infinity;p.wake();return p.element.dataset.pose}})()") == "sleep"
        self.shot("skin-sleep")
        self.p.js(f"{pet}.element.dispatchEvent(new MouseEvent('mousedown',{{bubbles:true}}));true")
        assert self.p.js(f"{pet}.element.dataset.pose") == "hop"
        # tmux 在那一行问你话，或者你自己改过样子，就露出原来的
        self.p.js(f"{view(name)}.send('\x02,');true")
        self.p.wait(f"{bar}.hidden", "改名的时候让开")
        self.p.js(f"{view(name)}.send('\x1b');true")
        self.p.wait(f"!{bar}.hidden", "问完了再盖上")
        tmux("set", "-g", "status-position", "top", sock=OUT)
        self.p.wait(f"!{bar}.hidden&&{bar}.dataset.side==='top'", "放在上面也认得")
        self.shot("skin-top")
        tmux("set", "-g", "status-left", "我的 #S ", sock=OUT)
        self.p.wait(f"{bar}.hidden", "自己改过的照你的来", 20)
        tmux("new-session", "-d", "-s", "别的", "bash --norc", sock=OUT)
        self.p.wait(f"!!{side('tmux:别的')}", "侧栏里有", 8)
        self.p.js("openSession('tmux:别的');true")
        self.p.wait(state_is("tmux:别的", "open"), "接上")
        self.p.wait(f"{view('tmux:别的')}.element.style.getPropertyValue('--bar-bottom')==='0px'", "认不出来的不留空", 8)
        # 自己开的终端都关了，刷新的时候不会又冒出来一个
        for own in sessions():
            tmux("kill-session", "-t", "=" + own)
        self.until(lambda: not sessions(), "都关了")
        self.open()
        self.p.wait(f"!!{side('tmux:别的')}", "侧栏里有", 8)
        time.sleep(1)
        assert not sessions(), sessions()

    def t42_pane_borders(self):
        """自己 tmux 里的分格：不用正好按在线上，也能拖。"""
        tmux("new-session", "-d", "-s", "split", "-x", "150", "-y", "40", "bash --norc", sock=OUT)
        tmux("set", "-g", "mouse", "on", sock=OUT)
        tmux("split-window", "-h", "-t", "split", "bash --norc", sock=OUT)
        name = "tmux:split"
        self.p.wait(f"!!{side(name)}", "侧栏里有", 8)
        self.p.js(f"openSession('{name}');true")
        self.p.wait(state_is(name, "open"), "接上")
        info = lambda f: tmux("list-panes", "-t", "split", "-F", f"#{{{f}}}", sock=OUT).split()
        def until(ok, why):
            end = time.time() + 5
            while not ok():
                assert time.time() < end, f"{why}：{info('pane_width')} {info('pane_height')}"
                time.sleep(0.05)
        until(lambda: sum(map(int, info("pane_width"))) + 1 == self.p.js(f"{view(name)}.term.cols"), "大小跟上")
        self.p.js("refreshSessions().then(()=>true)")
        def spot(column, row):  # 那一格的左上角，和一格多大
            return self.p.js(f"(({{term,screen}})=>{{const r=screen.querySelector('.xterm-screen').getBoundingClientRect();const w=r.width/term.cols,h=r.height/term.rows;return [r.x+{column}*w,r.y+{row}*h,w,h]}})({view(name)})")
        grip = f"{view(name)}.element.dataset.grip"
        def drag(x0, y0, x1, y1):
            self.p.mouse("mouseMoved", x0, y0)
            self.p.mouse("mousePressed", x0, y0, button="left", buttons=1, clickCount=1)
            for i in range(1, 9):
                self.p.mouse("mouseMoved", x0 + (x1 - x0) * i / 8, y0 + (y1 - y0) * i / 8, button="left", buttons=1)
                time.sleep(0.02)
            self.p.mouse("mouseReleased", x1, y1, button="left", clickCount=1)
        def hover(x, y, want, why):
            end = time.time() + 5
            while True:
                self.p.mouse("mouseMoved", x, y + 30)
                self.p.mouse("mouseMoved", x, y)
                if self.p.js(f"{grip}??null") == want:
                    return
                assert time.time() < end, why
                time.sleep(0.1)
        # 线右边 5 个像素，已经在旁边那一格里了
        left = int(info("pane_width")[0])
        x, y, w, h = spot(left, 10)
        hover(x + w + 5, y, "x", "右边一点也算")
        self.shot("panes")
        assert self.p.js(f"getComputedStyle({view(name)}.element.querySelector('.xterm-screen')).cursor") == "col-resize"
        hover(x - 5, y, "x", "左边一点也算")
        hover(x + w + 25, y, None, "离远了不算")
        drag(x + w + 5, y, x + w + 5 - 20 * w, y)
        until(lambda: int(info("pane_width")[0]) == left - 20, "往左 20 列")
        x, y, w, h = spot(left - 20, 10)
        hover(x - 5, y, "x", "挪过以后，在新的地方")
        drag(x - 5, y, x - 5 + 33 * w, y + 90)  # 手歪了也没关系
        until(lambda: int(info("pane_width")[0]) == left + 13, "往右 33 列")
        # 只按一下不动
        x, y, w, h = spot(left + 13, 10)
        hover(x + w + 4, y, "x", "还能抓")
        drag(x + w + 4, y, x + w + 4, y)
        time.sleep(0.3)
        assert int(info("pane_width")[0]) == left + 13, "没动却挪了"
        # 上下分格，状态栏放在上面
        tmux("set", "-g", "status-position", "top", sock=OUT)
        tmux("split-window", "-v", "-t", "split:.1", "bash --norc", sock=OUT)  # 右边那格
        wide, tall = int(info("pane_width")[0]), info("pane_height")
        x, y, w, h = spot(wide + 20, int(tall[1]) + 1)
        hover(x, y - 2, "y", "上下的线")
        drag(x, y - 2, x, y - 2 - 6 * h)
        until(lambda: int(info("pane_height")[1]) == int(tall[1]) - 6, "往上 6 行")
        x, y, w, h = spot(wide, 4)
        hover(x - 5, y, "x", "状态栏在上面，左右的也还对")
        # 放大了一格就没有线了；格子里照样能拖着选字
        tmux("resize-pane", "-Z", "-t", "split", sock=OUT)
        self.p.js("refreshSessions().then(()=>true)")
        hover(x - 5, y, None, "放大以后没有线")
        tmux("resize-pane", "-Z", "-t", "split", sock=OUT)
        self.p.js("refreshSessions().then(()=>true)")
        hover(x - 5, y, "x", "还原以后又有")
        x, y, w, h = spot(3, 5)
        drag(x, y, x + 10 * w, y)
        assert int(info("pane_width")[0]) == wide

    def t32_more_settings(self):
        name = self.p.js("dock.activePanel.view.content.name")
        self.ready(name)
        page = lambda p: (self.p.js("settingsDialog.open||openSettings();true"), self.p.click(f"#settings [data-page={p}]"))
        put = lambda s: self.p.click(f"#settings [data-set='{s}']")
        # 文件栏的排序和删除前先问
        top = self.home / "取"
        for i, (f, size) in enumerate((("a", 1), ("b", 300), ("c", 20))):
            (top / f).write_text("x" * size)
            os.utime(top / f, (1e9 + i, 1e9 + i))
        os.utime(top / "数据 1.csv", (1, 1))
        self.p.js("loadFiles();true")
        shown = lambda want: self.p.wait(f"[...document.querySelectorAll('.tree .node')].filter(n=>n.dataset.path.startsWith({json.dumps(str(top) + '/')})).map(n=>n.querySelector('.name').textContent).join()==={json.dumps(want)}", want + self.p.js("';现在：'+[...document.querySelectorAll('.tree .node')].map(n=>n.innerText.replaceAll('\\n','|')).join()"))
        shown("里,数据 1.csv,a,b,c")
        page("files")
        self.shot("settings-files")
        put("sort=newest")
        shown("里,c,b,a,数据 1.csv")
        put("sort=size")
        shown("里,数据 1.csv,b,c,a")
        put("foldersFirst")
        shown("数据 1.csv,b,c,a,里")
        put("confirmDelete")
        self.p.key("Escape")
        self.p.js(f"trash({json.dumps(str(top / 'a'))});true")
        self.p.wait("document.querySelector('#toast').innerText.includes('「a」移到了回收站')", "关掉以后直接删")
        assert not (top / "a").exists()
        self.p.js("setFiles(false);true")
        # 提醒
        page("news")
        put("sound")
        self.p.wait("audio?.state==='running'", "响一声")
        put("notifyWhat=waiting")
        self.p.wait("!document.querySelector('[data-set^=long]')", "只等 Claude 时不用选多久")
        put("notifyWhat=done")
        put("long=60")
        self.shot("settings-news")
        kinds = self.p.js("[['done',30],['done',90],['waiting',90]].map(([kind,seconds])=>wanted({kind,seconds}))")
        assert kinds == [False, True, False], kinds
        # 外观
        page("look")
        put("accent=custom")
        self.p.js("(i=>{i.value='#ff0000';i.onchange()})(document.querySelector('[data-set=accentCustom]'));true")
        self.p.wait("document.documentElement.style.getPropertyValue('--accent')==='#ff0000'", "自己挑的颜色")
        put("theme=auto")
        put("autoLight=mint")
        self.p.wait("document.documentElement.dataset.theme==='mint'", "白天用薄荷")
        self.p.cdp("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "dark"}])
        put("autoDark=night")
        self.p.wait("document.documentElement.dataset.theme==='night'", "晚上用夜蓝")
        self.shot("settings-auto")
        self.p.cdp("Emulation.setEmulatedMedia", features=[])
        # 终端
        page("term")
        put("stamp")
        put("copySelect")
        put("start=custom")
        self.p.click("[data-set=startPath]")
        self.p.key("Backspace")
        self.p.js("(i=>{i.value='~/取';i.onchange()})(document.querySelector('[data-set=startPath]'));true")
        self.shot("settings-term2")
        self.p.key("Escape")
        self.cmd(name, "echo 选中我", "选中我")
        assert self.p.js(f"/^\\d\\d:\\d\\d$/.test({last(name)}.querySelector('.when').innerText)"), "几点跑的"
        self.p.js("window.copied=null;document.addEventListener('copy',()=>{window.copied=(document.activeElement.value??'')||getSelection().toString()},true);true")
        x, y, w, h = self.p.js(f"(r=>[r.x,r.y,r.width,r.height])({last(name)}.querySelector('.output .line').getBoundingClientRect())")
        self.p.drag(x + 1, y + h / 2, x + 100, y + h / 2)
        self.p.wait("window.copied==='选中我'", "选中就复制")
        assert self.p.js("getSelection().toString()") == "选中我", "复制完还选着"
        c = self.new()
        self.p.wait(f"{view(c)}.cwd.endsWith('/取')", "开在固定的文件夹")
        # 设备之间：存成公用的，换一台（清掉这台的）再取
        page("app")
        self.p.js("[...document.querySelectorAll('#settings button')].find(b=>b.textContent.includes('存成公用的')).click()")
        self.until(lambda: (self.tmp / "state/prefs.json").exists(), "存到服务器")
        self.p.wait("(t=>{const r=t.getBoundingClientRect();return t.innerText.includes('存好了')&&t.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)??document.body)||t.matches(':popover-open')})(document.querySelector('#toast'))", "提示条在设置窗口上面")
        self.shot("settings-app2")
        self.p.js("setPrefs({...DEFAULTS,lang:prefs.lang});true")
        self.p.js("[...document.querySelectorAll('#settings button')].find(b=>b.textContent==='用公用的设置').click()")
        self.p.wait("prefs.stamp&&prefs.accentCustom==='#ff0000'&&prefs.startPath==='~/取'&&prefs.long==='60'&&prefs.autoLight==='mint'", "都换过来了")
        self.p.key("Escape")

    def t27_phone(self):
        b = self.new()
        self.p.js("ACTIONS.columns();true")
        time.sleep(0.8)
        saved = lambda: json.dumps(json.loads((self.tmp / "state/layout.json").read_text())["grid"])
        before = saved()
        self.p.cdp("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=1, mobile=True)  # 模拟成 2 倍屏，Chrome 会把 WebGL 画大一倍，真的 2 倍屏没有这个问题
        self.p.cdp("Emulation.setTouchEmulationEnabled", enabled=True)
        self.open()
        self.ready(b)
        shown = "[...document.querySelectorAll('.term')].filter(t=>t.offsetWidth>0&&t.checkVisibility({visibilityProperty:true})).map(t=>[t.dataset.session,t.offsetWidth])"
        self.p.wait(f"{shown}.length===1&&{shown}[0]?.[1]>=388", "只看一个，占满宽度")
        self.type(self.a if self.p.js(shown)[0][0] == self.a else b, "echo phone-$((1+1))")
        self.p.wait("document.body.innerText.includes('phone-2')", "能用")
        self.shot("phone")
        assert self.p.js("document.documentElement.scrollWidth") <= 390
        self.p.click("#bar button")
        self.p.wait("document.querySelector('#side').getBoundingClientRect().x===0", "抽屉打开")
        self.shot("phone-drawer")
        self.p.click(f'#sessions [data-session="{self.a}"]')
        self.p.wait(f"{shown}[0]?.[0]==={json.dumps(self.a)}&&{shown}.length===1&&document.querySelector('#side').getBoundingClientRect().right<=0", "换一个，抽屉收起")
        # 键盘上没有的键
        key = lambda label: self.p.js(f"[...document.querySelectorAll('#keys button')].find(b=>b.textContent==={json.dumps(label)}).click()")
        self.cmd(self.a, "echo history", "history")
        key("↑")
        self.p.wait(f"{view(self.a)}.composer.input.value==='echo history'", "↑ 翻历史")
        self.p.js(f"{view(self.a)}.composer.set('');true")
        self.type(self.a, "cat -v")
        self.p.wait(mode_is(self.a, "stream"), "程序在跑")
        self.p.js("activeView().focus();true")
        key("Esc")
        key("→")
        self.p.key("Enter")
        self.p.wait(f"{last(self.a)}.innerText.includes('^[^[[C')", "Esc 和方向键")
        key("Ctrl")
        self.p.text("c")
        self.p.wait(mode_is(self.a, "idle"), "Ctrl 再点 c 就停")
        # 手指上划
        self.type(self.a, "less /etc/services")
        self.p.wait(mode_is(self.a, "full"), "整屏")
        self.p.wait(f"(v=>v.term.element.getBoundingClientRect().height<=v.screen.offsetHeight)({view(self.a)})", "画面不出框")
        time.sleep(0.4)
        self.shot("phone-full")
        self.p.key("q")
        self.p.wait(mode_is(self.a, "idle"), "退出")
        self.p.click("#bar [title='文件']")
        self.p.wait("document.querySelector('#files').getBoundingClientRect().width===390&&document.querySelectorAll('.tree .node').length>1", "文件栏占满")
        self.shot("phone-files")
        self.p.click("#files [title='关掉这一栏']")
        self.p.js("openSettings('term');true")
        time.sleep(0.3)
        self.shot("phone-settings")
        self.p.js("settingsDialog.close();true")
        # 手机上看过以后，电脑上还是左右并排
        self.p.cdp("Emulation.setTouchEmulationEnabled", enabled=False)
        self.p.cdp("Emulation.setDeviceMetricsOverride", width=1440, height=900, deviceScaleFactor=1, mobile=False)
        self.p.wait(f"{shown}.length===2", "变宽就恢复分屏")
        time.sleep(0.6)
        assert "maximizedNode" not in saved() and saved().count('"leaf"') == before.count('"leaf"') == 2, saved()

    def t16_arrange(self):
        self.ready(self.a)
        while self.p.js("window.webterm.dock().panels.length") < 4:
            self.new()
        box = lambda: self.p.js("window.webterm.dock().panels.map(p=>(r=>[r.x,r.y,r.width,r.height])(p.view.content.element.getBoundingClientRect()))")
        def pick(key):
            self.p.click("#arrange-btn")
            if key == "columns":
                self.shot("arrange-menu")
            self.p.click(f"#arrange [data-arrange={key}]")
            time.sleep(0.4)
            self.shot(f"arrange-{key}")
            return box()
        for start in ("tabs", "grid"):  # 从哪种摆法出发，结果都一样
            pick(start)
            b = pick("columns")
            assert max(r[2] for r in b) - min(r[2] for r in b) < 6 and len({round(r[0] / 20) for r in b}) == 4 and len({r[1] for r in b}) == 1, f"左右并排不匀：{b}"
            b = pick("rows")
            assert max(r[3] for r in b) - min(r[3] for r in b) < 6 and len({round(r[1] / 20) for r in b}) == 4 and len({r[0] for r in b}) == 1, f"上下并排不匀：{b}"
            b = pick("grid")
            assert max(r[2] for r in b) - min(r[2] for r in b) < 6 and max(r[3] for r in b) - min(r[3] for r in b) < 6 and len({(round(r[0] / 20), round(r[1] / 20)) for r in b}) == 4, f"网格不匀：{b}"
        names = self.p.js("window.webterm.dock().panels.map(p=>p.view.content.name)")
        self.cmd(names[3], "echo grid-ok", "grid-ok")
        # 拖到另一个终端的下边缘，变成上下并排
        pick("tabs")
        tab = self.p.js(f"(r=>[r.x+r.width/3,r.y+r.height/2])(window.webterm.dock().getPanel('cards:{names[1]}').view.tab.element.getBoundingClientRect())")
        front = self.p.js("window.webterm.dock().activePanel.view.content.name")
        x, y, w, h = self.p.rect(term(front))
        self.p.drag(*tab, x + w / 2, y + h * 0.93)
        self.p.wait(f"(t=>t&&t.getBoundingClientRect().y>{y + h * 0.3})(document.querySelector({json.dumps(term(names[1]))}))", "拖到下边缘变成上下并排")

    def t99_no_page_errors(self):
        assert not self.errors, self.errors

    def main(self, group):
        self.note, self.errors = "", []
        self.open()
        self.until(sessions, "第一次来自动给一个终端")
        self.a = self.ready(sessions().pop())
        for n in sorted(x for x in dir(self) if x[0] == "t" and x[1:3].isdigit() and int(x[1:3]) in (*GROUPS[group], 99)):
            t = time.time()
            try:
                getattr(self, n)()
                print(f"ok    {n}  {time.time() - t:.1f}s", flush=True)
            except Exception as e:
                self.fails.append(n)
                self.shot(f"FAIL-{n}")
                print(f"FAIL  {n}: {type(e).__name__}: {e}", flush=True)
                if self.stop:
                    print(self.errors, [e["params"]["exceptionDetails"].get("exception", {}).get("description") for e in self.p.events if e["method"] == "Runtime.exceptionThrown"])
                    print((self.tmp / "server.log").read_text()[-2000:])
                    break
            self.errors += [e["params"]["exceptionDetails"].get("exception", {}).get("description", "?")
                            for e in self.p.events if e["method"] == "Runtime.exceptionThrown"]
            self.p.events = []
        if self.note:
            print(self.note)
        return not self.fails


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", type=Path)
    ap.add_argument("--stop", action="store_true", help="第一个失败就停")
    ap.add_argument("--group", choices=GROUPS)
    args = ap.parse_args()
    if not args.group:
        runs = [subprocess.Popen([sys.executable, __file__, "--group", g, *sys.argv[1:]]) for g in GROUPS]
        sys.exit(any([r.wait() for r in runs]))
    r = Run(args.shots)
    r.stop = args.stop
    try:
        good = r.main(args.group)
    finally:
        r.close()
    sys.exit(0 if good else 1)
