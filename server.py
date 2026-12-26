#!/usr/bin/env python3
"""WebTerm —— 浏览器里的终端。用法和安全说明见 README.zh-CN.md。"""

import argparse
import asyncio
import base64
import codecs
import contextlib
import contextvars
import ctypes
import errno
import fcntl
import getpass
import hashlib
import ipaddress
import itertools
import json
import os
import re
import secrets
import shlex
import shutil
import signal
import socket
import stat
import string
import struct
import sys
import termios
import time
import weakref
from pathlib import Path
from urllib.parse import quote, unquote_to_bytes, urlsplit

from aiohttp import WSMsgType, web

import login
import notes
import revive
import splits
import sysmon

MAC = sys.platform == "darwin"
if MAC:
    import macos
    BASH = macos.bash()
else:
    BASH = "bash"

ROOT = Path(__file__).resolve().parent
sys.path.append(str(ROOT.parent / "portboard"))
try:
    import sso  # 统一登录，密码和证书都归 Port Board 管。没有它就用自己的密码，见 login.py
except ImportError:
    sso = None

NAME_MAX = 60
LAYOUT_MAX = 1024 * 1024
HEARTBEAT = 20

# 没被浏览器确认的输出超过 PAUSE 就不再读 PTY，降到 RESUME 以下再继续。
# 否则 `yes` 这种输出会在网络和浏览器里排起长队，Ctrl+C 要等队列放完才看得到效果。
PAUSE, RESUME = 512 * 1024, 256 * 1024

CLOSE_ENDED, CLOSE_DETACHED, CLOSE_MISSING = 4001, 4002, 4004

OUTSIDE = "tmux:"  # 用户自己那份 tmux 里的会话在接口里带这个前缀；tmux 的会话名不能有冒号，不会撞
ENGINE = web.AppKey("engine", "Engine")
MONITOR = web.AppKey("monitor", sysmon.Monitor)
STATE_DIR = web.AppKey("state_dir", Path)
SOCKETS = web.AppKey("sockets", weakref.WeakSet)
NOTES = web.AppKey("notes", tuple)  # (notes.Notes, 锁)
LOGIN = web.AppKey("login", object)  # login.py 里的一种；没开 --lan 就是 None

TAILNET = ipaddress.ip_network("100.64.0.0/10")


def read_json(path, kind):
    """没有、坏了、或者不是 kind，都当作没有。"""
    try:
        value = json.loads(path.read_bytes())
    except (OSError, ValueError):
        return None
    return value if isinstance(value, kind) else None


def write_file(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


# ---------- 谁能进来 ----------


def tcp_owner(table, client, server):
    """在 /proc/net/tcp 的内容里找 client→server 这条连接，返回客户端 socket 的 uid，没有就 None。"""

    def encode(addr):
        return f"{socket.inet_aton(addr[0])[::-1].hex()}:{addr[1]:04x}".upper()

    wanted = [encode(client), encode(server)]
    for line in table.splitlines()[1:]:
        fields = line.split()
        if fields[1:3] == wanted:
            return int(fields[7])
    return None


def connection_owner(client, server):
    """本机的一条连接，那一头是哪个用户的。"""
    if MAC:
        return macos.tcp_owner(macos.tcp_table(), client, server)
    return tcp_owner(Path("/proc/net/tcp").read_text(), client, server)


def parse_host(value):
    """Host 头 → (小写主机名, 端口或 None)；不像话的返回 (None, None)。"""
    if re.fullmatch(r"[A-Za-z0-9._:\[\]-]+", value):
        try:
            url = urlsplit("//" + value)
            return url.hostname, url.port
        except ValueError:
            pass
    return None, None


def host_allowed(host):
    """防 DNS rebinding：攻击者的域名总是带点的公网域名，这里只放行不可能是它的名字。"""
    name, _ = parse_host(host)
    if not name:
        return False
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return ("." not in name and ":" not in name) or name.endswith(".ts.net")


def same_origin(origin, host):
    try:
        url = urlsplit(origin)
        default = {"http": 80, "https": 443}.get(url.scheme)
        name, port = parse_host(host)
        return bool(default and name) and (url.hostname, url.port or default) == (name, port or default)
    except ValueError:
        return False


CHINESE = contextvars.ContextVar("chinese", default=False)


def say(zh, en):
    """给人看的话，按这个请求要的语言来。"""
    return zh if CHINESE.get() else en


@web.middleware
async def language(request, handler):
    CHINESE.set(request.headers.get("Accept-Language", "").lower().startswith("zh"))
    return await handler(request)


@web.middleware
async def guard(request, handler):
    peer = request.get_extra_info("peername")
    ours = request.get_extra_info("sockname")
    if not peer or not ours:
        raise web.HTTPForbidden(text=say("连接已经断了", "The connection is gone"))
    local = ipaddress.ip_address(ours[0]).is_loopback
    if local and connection_owner(peer, ours) != os.getuid():
        raise web.HTTPForbidden(text=say("只接受本用户自己的连接", "Only connections from this user are accepted"))
    host = request.headers.get("Host", "")
    if not host_allowed(host):
        raise web.HTTPForbidden(text=say("不认识的 Host", "Unknown Host"))
    changes_something = request.method not in ("GET", "HEAD") or "Upgrade" in request.headers
    if changes_something and not same_origin(request.headers.get("Origin", ""), host):
        raise web.HTTPForbidden(text=say("Origin 和 Host 对不上", "Origin does not match Host"))
    gate = request.app[LOGIN]
    if not local and not (gate and gate.valid(request.cookies)):
        own = isinstance(gate, login.Password)
        if own and request.path == gate.page:
            return await handler(request)
        if gate and request.path == "/":
            raise web.HTTPSeeOther(gate.page if own else gate.where(host, parse_host(host)[0]))
        raise web.HTTPUnauthorized(text=say("要先登录", "Log in first"))
    return await handler(request)


async def login_page(request):
    page = string.Template((ROOT / "static/login.html").read_text()).substitute(
        lang=say("zh", "en"), password=say("密码", "Password"), enter=say("进入", "Log in"),
        forgot=say("忘了密码？在服务器上运行：", "Forgot it? Run this on the server:"))
    return web.Response(text=page, content_type="text/html")


async def log_in(request):
    try:
        password = json.loads(await request.read())["password"]
        if not isinstance(password, str) or len(password) > 1000:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise web.HTTPBadRequest(text=say("要有 password", "password is needed"))
    gate = request.app[LOGIN]
    token = await gate.attempt(password, request.remote)
    if token is None:
        raise web.HTTPTooManyRequests(text=say("试的人太多了，等一会儿再来", "Too many attempts, try again in a moment"))
    if not token:
        raise web.HTTPForbidden(text=say("密码不对", "Wrong password"))
    response = web.Response(status=204)
    response.set_cookie(gate.COOKIE, token, max_age=gate.AGE, secure=True, httponly=True, samesite="Lax")
    return response


def is_local(request):
    return ipaddress.ip_address(request.get_extra_info("sockname")[0]).is_loopback


async def show_access(request):
    """设置里「访问」那一页要的：怎么登录，从哪些地址能打开。"""
    gate = request.app[LOGIN]
    kind = None if gate is None else "none" if isinstance(gate, login.Nobody) else "password" if isinstance(gate, login.Password) else "portboard"
    port = request.get_extra_info("sockname")[1]
    found = [{"url": f"http://{address}:{port}/", "tailscale": True} for address in await asyncio.to_thread(login.own_tailnet)]
    if gate:
        for address in await asyncio.to_thread(login.addresses):
            tail = ipaddress.ip_address(address) in TAILNET
            if gate.tailnet or not tail:
                found.append({"url": f"https://{address}:{port}/", "tailscale": tail})
    return web.json_response({"login": kind, "local": is_local(request), "min": login.PASSWORD_MIN, "addresses": found})


async def change_password(request):
    """在设置里换密码。这台电脑自己（回环）不用输旧密码，和它本来就不用登录一样；从别的设备来要输对旧密码。"""
    gate = request.app[LOGIN]
    if not isinstance(gate, login.Password) or isinstance(gate, login.Nobody):
        raise web.HTTPConflict(text=say("现在没有用 WebTerm 自己的密码", "WebTerm is not using its own password"))
    try:
        body = json.loads(await request.read())
        current, new = body.get("current", ""), body["new"]
        if not isinstance(current, str) or not isinstance(new, str) or len(current) > 1000 or len(new) > 1000:
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError):
        raise web.HTTPBadRequest(text=say("要有新密码", "A new password is needed"))
    if len(new) < login.PASSWORD_MIN:
        raise web.HTTPBadRequest(text=say(f"新密码至少 {login.PASSWORD_MIN} 个字符", f"Use at least {login.PASSWORD_MIN} characters"))
    local = is_local(request)
    if not local:
        token = await gate.attempt(current, request.remote)  # 和登录一样：错了等一秒，排队的太多就拒绝
        if token is None:
            raise web.HTTPTooManyRequests(text=say("试的人太多了，等一会儿再来", "Too many attempts, try again in a moment"))
        if not token:
            raise web.HTTPForbidden(text=say("旧密码不对", "The current password is wrong"))
    await asyncio.to_thread(gate.set, new)
    response = web.Response(status=204)
    if not local:  # 签名的钥匙换了，别的设备都要重新登录，这一台接着用
        response.set_cookie(gate.COOKIE, gate.issue(), max_age=gate.AGE, secure=True, httponly=True, samesite="Lax")
    return response


async def response_headers(request, response):
    response.headers["X-Frame-Options"] = "DENY"
    if not request.path.startswith("/static/vendor/"):
        response.headers["Cache-Control"] = "no-cache"


# ---------- 局域网入口 ----------


def https_redirect(head):
    """明文 HTTP 请求的开头 → 跳到同一地址 https 的响应；看不懂就 b""。"""
    lines = head.decode("latin-1").split("\r\n")
    path = re.fullmatch(r"(?:GET|HEAD) (/[!-~]*) HTTP/1\.[01]", lines[0])
    host = next((line[5:].strip() for line in lines[1:] if line.lower().startswith("host:")), "")
    if not path or not host_allowed(host):
        return b""
    return (f"HTTP/1.1 307 Temporary Redirect\r\nLocation: https://{host}{path[1]}\r\n"
            "Content-Length: 0\r\nConnection: close\r\n\r\n").encode("latin-1")


async def lan_connection(conn, handler, context, tailnet):
    """TLS 交给 aiohttp；明文 HTTP 只回一个跳转，这样直接敲 IP:端口 也能打开。"""
    loop = asyncio.get_running_loop()
    try:
        if tailnet or ipaddress.ip_address(conn.getsockname()[0]) not in TAILNET:
            async with asyncio.timeout(10):
                ready = loop.create_future()
                loop.add_reader(conn, lambda: ready.done() or ready.set_result(None))
                try:
                    await ready
                finally:
                    loop.remove_reader(conn)
                if conn.recv(1, socket.MSG_PEEK) == b"\x16":  # TLS 握手的第一个字节
                    await loop.connect_accepted_socket(handler, conn, ssl=context)
                    return
                await loop.sock_sendall(conn, https_redirect(await loop.sock_recv(conn, 8192)))
    except (OSError, TimeoutError):  # ssl.SSLError 也是 OSError
        pass
    conn.close()


def lan_socket(port):
    sock = socket.socket()
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    # 和 127.0.0.1 那个同端口并存；内核把连接交给地址更具体的那个，所以回环流量不会到这里
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    sock.setblocking(False)
    sock.bind(("0.0.0.0", port))
    sock.listen(128)
    return sock


async def lan_accept(sock, handler, context, tailnet):
    tasks = set()
    while True:
        try:
            conn, _ = await asyncio.get_running_loop().sock_accept(sock)
        except OSError:
            await asyncio.sleep(0.5)  # 多半是文件描述符用完了
            continue
        task = asyncio.create_task(lan_connection(conn, handler, context, tailnet))
        tasks.add(task)
        task.add_done_callback(tasks.discard)


# ---------- tmux ----------


class TmuxError(Exception):
    pass


def clean_name(text):
    """你敲的字 → tmux 能用的会话名，一个能用的字都没有就 ""。"""
    text = "".join(c for c in text if c.isprintable())
    text = re.sub(r"[.:$\\]", "_", text)  # . 和 : 是 tmux 用来分隔窗口和面板的；$ 和 \ 它会自己再加反斜杠
    return re.sub(r"^[\s=@%+\-!{~^]+", "", text)[:NAME_MAX].strip()  # 这些开头的，在 -t 后面有别的意思


def argument(text):
    """当参数交给 tmux：结尾的分号会被当成命令分隔。"""
    return re.sub(r";$", r"\\;", text)


def literal(name):
    """会话名还会被当成格式展开，#(…) 甚至会执行。"""
    return argument(name.replace("#", "##"))


class Tmux:
    FIELDS = ("session_id", "session_created", "session_attached", "session_windows", "@webterm_log", "@webterm_title",
              "window_visible_layout", "session_name", "pane_current_command", "pane_current_path")
    FORMAT = "\t".join("#{%s}" % f for f in FIELDS)
    NO_SERVER = re.compile(r"no server running|No such file or directory|server exited|lost server")

    def __init__(self, socket_name, *options):
        self.socket = socket_name
        # -u：不管继承到什么 locale 都按 UTF-8 走
        self.argv = ["tmux", "-u", "-L", socket_name, *options]
        # tmux 可能是由我们拉起来的，systemd 给本服务的那几个别传进你的 shell
        self.env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE", "PYTHONUNBUFFERED", "INVOCATION_ID", "MANAGERPID", "SYSTEMD_EXEC_PID")}
        self.env["TERM"] = "xterm-256color"
        self.env.setdefault("LANG", "C.UTF-8")

    async def run(self, *args, before=()):
        proc = await asyncio.create_subprocess_exec(
            *before, *self.argv, *args, env=self.env,
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        out, err = await proc.communicate()
        if proc.returncode:
            raise TmuxError(err.decode(errors="replace").strip())
        return out.decode(errors="replace")

    @contextlib.asynccontextmanager
    async def apart(self):
        """我们要是 systemd 起的服务，tmux 就先单独起好，待在自己那一处：内存爆了的时候，系统不会把它和网页服务一起杀掉。"""
        empty = None
        if os.environ.get("INVOCATION_ID") and shutil.which("systemd-run") and not await self.sessions():
            # 只起一个空的：新版 systemd-run 会把参数里的 $ 当成变量换掉，会话编号、文件夹名都不能经过它
            with contextlib.suppress(TmuxError):  # 起不来就算了，开第一个会话时 tmux 会自己起
                empty = (await self.run("start-server", ";", "show-options", "-sv", "exit-empty", ";", "set-option", "-s", "exit-empty", "off",
                                        before=("systemd-run", "--user", "--scope", "--quiet", "--collect", "--"))).strip()
        try:
            yield
        finally:
            if empty:
                await self.run("set-option", "-s", "exit-empty", empty)

    async def sessions(self):
        try:
            out = await self.run("list-sessions", "-F", self.FORMAT)
        except TmuxError as e:
            if self.NO_SERVER.search(str(e)):
                return []
            raise
        rows = (line.split("\t", len(self.FIELDS) - 1) for line in out.splitlines())
        return [
            {"id": i, "name": name, "created": int(created), "attached": int(attached), "windows": int(windows),
             "log": log, "title": title, "layout": layout, "command": command, "cwd": cwd}
            for i, created, attached, windows, log, title, layout, name, command, cwd in rows
        ]

    async def find(self, name):
        return next((s for s in await self.sessions() if s["name"] == name), None)

    async def rename(self, session, name):
        """改会话的名字，返回改成了什么；重名返回 None。"""
        try:
            await self.run("rename-session", "-t", session["id"], "--", literal(name),
                           ";", "set-option", "-u", "-t", session["id"], "@webterm_title")  # 旧版另存的显示名，不要了
        except TmuxError as e:
            if "duplicate session" in str(e):
                return None
            raise
        return (await self.run("display-message", "-p", "-t", session["id"], "#{session_name}")).rstrip("\n")

    async def kill(self, name):
        session = await self.find(name)
        if session:
            try:
                await self.run("kill-session", "-t", session["id"])
            except TmuxError:
                if await self.find(name):
                    raise

    async def even_panes(self, target, **how):
        """target 是会话或窗格，说的是它在的那个窗口。"""
        layout = (await self.run("display-message", "-p", "-t", target, "#{window_layout}")).strip()
        if better := splits.even(layout, **how):
            await self.run("select-layout", "-t", target, better)

    async def add_pane(self, session):
        """在正用着的那一格右边加一格，待在同一个文件夹，然后把这一排分匀。"""
        pane = (await self.run("split-window", "-h", "-P", "-F", "#{pane_id}", "-t", f"{session['id']}:", "-c", "#{pane_current_path}")).strip()
        await self.even_panes(pane, pick=lambda tree: splits.row_of(tree, pane), kinds="h")

    async def go_window(self, session, act, index):
        """换到第 index 号窗口，正好是下一个还没有的号就新建。中间隔着空号的多半是按错了，不动，告诉你下一个是几号。"""
        at = f"{session['id']}:"
        have = [int(n) for n in (await self.run("list-windows", "-t", at, "-F", "#{window_index}")).split()]
        if act in ("next", "previous"):
            if len(have) > 1:
                await self.run(f"{act}-window", "-t", at)
        elif act == "go" and index in have:
            await self.run("select-window", "-t", f"{at}{index}")
        elif act == "add" or index <= max(have) + 1:
            await self.run("new-window", "-t", at if act == "add" else f"{at}{index}", "-c", "#{pane_current_path}")
        else:
            return {"free": max(have) + 1}
        return {}

    async def close_pane(self, session, sure=None):
        """关掉正用着的那一格，剩下的分匀。有程序在跑，或者关了它窗口也没了，就先不动，返回要问的事；问过了把窗格编号传进来。"""
        out = await self.run("list-panes", "-s", "-t", session["id"], "-F", "#{pane_id}\t#{window_active}#{pane_active}\t#{pane_pid}\t#{window_panes}\t#{session_windows}\t#{window_layout}")
        found = next((row for line in out.splitlines() if (row := line.split("\t", 5)) and (row[0] == sure if sure else row[1] == "11")), None)
        if found is None:
            return {}  # 问的时候它自己已经没了
        pane, _, pid, count, windows, layout = found
        last = None if count != "1" else "window" if windows != "1" else "session"
        program = foreground(int(pid))
        if not sure and (program or last):
            return {"pane": pane, "running": program[1] if program else "", "last": last}
        row = splits.row_of(splits.read(layout), pane)
        await self.run("kill-pane", "-t", pane)
        if row and len(splits.inside(row)) > 2:  # 只剩一格的话，这一排就不在了，没有要分的
            rest = [p for p in splits.panes(row) if p != pane]
            await self.even_panes(rest[0], pick=lambda tree: splits.row_with(tree, row["t"], rest), kinds=row["t"])
        return {}

    async def search(self, session, text, step, turn):
        """在 tmux 自己的历史里找，画面停在找到的地方，返回一共有几处。step：new 从最新的往上找，older / newer 接着找，stop 退出。
        turn：和上一步方向相反。这时 tmux 第一下会停在原来那处，要多走一下。"""
        pane = f"{session['id']}:"
        in_mode = await self.run("display-message", "-p", "-t", pane, "#{pane_in_mode}") == "1\n"
        keys = ("send-keys", "-t", pane, "-X")
        if step in ("new", "stop") and in_mode:
            await self.run(*keys, "cancel")
        if step == "stop":
            return 0
        # 和 tmux 一样：全是小写就不分大小写
        screen = await self.run("capture-pane", "-p", "-J", "-S", "-", "-t", pane)
        count = (screen.lower() if text == text.lower() else screen).count(text)
        if count and (step == "new" or not in_mode):
            await self.run("copy-mode", "-t", pane, ";", *keys, "search-backward-text", argument(text))
        elif count:
            go = (*keys, "search-again" if step == "older" else "search-reverse")
            await self.run(*go, *((";", *go) if turn else ()))
        return count

    def attach_argv(self, session_id):
        # -E：不然每次从网页接入，会话里的 DISPLAY、SSH_AUTH_SOCK 都会被本服务的环境冲掉
        return [*self.argv, "attach-session", "-E", "-t", session_id]


# ---------- 看守：跑完了，或者停下来等你了 ----------

WATCH_EVERY = 2
LONG = 10  # 秒。跑了这么久的才值得说一声
QUIET = 6  # 画面这么久没动，算停下来了
SHELLS = {"bash", "sh", "zsh", "fish", "dash"}
RUNNERS = re.compile(r"(python|node|bun|deno|ruby|perl|bash|sh|zsh|uv|npx|sudo|env|time|nohup)[\d.]*")
AGENTS = {"claude", "codex", "gemini", "opencode", "aider"}  # 整屏聊天的程序，做完了不会退出，要看画面动不动


if MAC:
    from macos import read_argv, terminal_group
else:
    def read_argv(pid):
        return [a for a in Path(f"/proc/{pid}/cmdline").read_bytes().decode(errors="replace").split("\0") if a]

    def terminal_group(pid):
        return int(Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[5])


def command_line(pid):
    try:
        argv = read_argv(pid)
    except OSError:
        return ""
    line = shlex.join(argv) if len(argv) > 1 else "".join(argv)  # 有的程序会把整条命令写进第一项
    return line if line.isprintable() and len(line) < 2000 else ""


def foreground(shell_pid):
    """这个窗格里正在前台跑的程序：(进程号, 名字)；停在提示符上就 None。bash train.sh 的名字是 train.sh。"""
    try:
        group = terminal_group(shell_pid)
        argv = read_argv(group)
    except (OSError, ValueError, IndexError):
        return None
    if not argv:
        return None
    names = [os.path.basename(a) for a in argv if not a.startswith("-")]
    if group == shell_pid and (not names or names[0] in SHELLS):
        return None
    code = "-c" in argv or "-e" in argv  # python3 -c '…'，后面跟的是代码不是名字
    name = next((n for n in names if not (code or RUNNERS.fullmatch(n))), names[0] if names else argv[0].lstrip("-"))
    return group, re.sub(r"\.(js|mjs|cjs)$", "", name)[:40]


class Watch:
    """盯一个窗格。每次 look 给它现在的样子，有值得说的就返回一条消息。"""

    def __init__(self):
        self.program = self.screen = self.moving = None
        self.started = self.moved = 0
        self.command = ""  # 完整的命令，重启后用得到

    def look(self, now, program, screen, touched):
        """touched：你最后一次在这个会话里按键的时间。你正用着，就不用说。"""
        news = None
        if program != self.program:
            if self.program and program is None and now - self.started >= LONG and now - touched >= QUIET:
                news = self.news(now, "done", now - self.started)
            self.program, self.started, self.screen, self.moving = program, now, screen, None
            self.command = command_line(program[0]) if program else ""
            return news
        if screen != self.screen:
            self.screen, self.moved = screen, now
            self.moving = self.moving or now
        elif self.moving and now - self.moved >= QUIET:
            busy = self.moved - max(self.moving, touched)  # 你打字时画面也在动，不算
            if program[1] in AGENTS and busy >= LONG:
                news = self.news(now, "waiting", busy)
            self.moving = None
        return news

    def news(self, now, kind, seconds):
        return {"kind": kind, "program": self.program[1], "seconds": round(seconds), "at": int(now)}


class Watcher:
    """一直看着一份 tmux。news：会话编号 → 最近一条还没人理的消息。"""

    def __init__(self, tmux):
        self.tmux, self.watches, self.news = tmux, {}, {}
        self.panes = None  # 上次看到的全部窗格；还没看过，或者没看成，就是 None

    async def look(self, now):
        try:
            self.panes = revive.parse(await self.tmux.run("list-panes", "-a", "-F", revive.FORMAT))
        except TmuxError as e:
            self.panes = [] if Tmux.NO_SERVER.search(str(e)) else None
            return
        panes = [(p["session_id"], p["pane_id"], p["pane_pid"]) for p in self.panes]
        try:
            clients = [line.split() for line in (await self.tmux.run("list-clients", "-F", "#{session_id} #{client_activity}")).splitlines()]
        except TmuxError:
            return
        touched = {}
        for session, at in (c for c in clients if len(c) == 2):
            touched[session] = max(touched.get(session, 0), int(at))
        programs = {pane: foreground(int(pid)) for _, pane, pid in panes}
        screens = await self.screens([pane for pane, program in programs.items() if program and program[1] in AGENTS])
        self.watches = {pane: self.watches.get(pane) or Watch() for pane in programs}
        self.news = {s: n for s, n in self.news.items() if s in {p[0] for p in panes} and n["at"] > touched.get(s, 0)}
        for session, pane, _ in panes:
            if news := self.watches[pane].look(now, programs[pane], screens.get(pane), touched.get(session, 0)):
                self.news[session] = news

    async def screens(self, panes):
        if not panes:
            return {}
        mark = secrets.token_hex(8)
        try:
            out = await self.tmux.run(*itertools.chain.from_iterable(
                ("display-message", "-p", "-t", pane, f"{mark}{pane}", ";", "capture-pane", "-p", "-t", pane, ";") for pane in panes))
        except TmuxError:  # 刚好关了一个，下一轮再看
            return {}
        return {part.partition("\n")[0]: hash(part) for part in out.split(mark)[1:]}

    async def run(self):
        while True:
            try:
                await self.look(time.time())
            except Exception as e:  # 看守出了错也不能停，更不能连累终端
                print(f"看守出错：{e!r}", file=sys.stderr, flush=True)
            self.after(time.time())
            await asyncio.sleep(WATCH_EVERY)

    def after(self, now):
        """每看完一次叫一下，Engine 会换掉它。"""


class Engine:
    """两份 tmux：own 是 webterm 自己的，用户看不见；outside 是用户平时用的，只能接上和结束。"""

    def __init__(self, own_socket, outside_socket, state_dir):
        self.own = Tmux(own_socket, "-f", str(ROOT / "engine.conf"))
        self.outside = Tmux(outside_socket)
        self.logs = state_dir / "log"
        self.commands = {}  # 录像 → (看到哪个文件, 看到哪里, 最近一条命令)
        self.order_file = state_dir / "order.json"  # 用户自己排的先后，所有设备共用
        self.watchers = [Watcher(self.own), Watcher(self.outside)]
        self.watchers[0].after = self.remember
        self.memory = revive.Memory(state_dir / "terminals.json")
        self.waiting = {}  # 重启后还没接着跑的：(自己的？, 窗格) → 当时的命令
        self.typing = set()

    def remember(self, now):
        """记下现在开着什么，重启后照着重开。"""
        alive = {}
        for own, watcher in zip((True, False), self.watchers):
            if watcher.panes is None:
                return
            commands = {}
            for pane, watch in watcher.watches.items():
                if watch.program and now - watch.started >= LONG:
                    commands[pane] = watch.command
                    self.waiting.pop((own, pane), None)
                elif command := self.waiting.get((own, pane)):
                    commands[pane] = command
            alive |= revive.entries(own, watcher.panes, commands)
        self.memory.update(now, alive)

    async def revive(self):
        """电脑重启过就把终端都开回来。要在接待网页之前做完，不然网页会以为它们没了。"""
        order = read_json(self.order_file, list) or []
        old = sorted(self.memory.load().items(), key=lambda item: (order.index(item[0]) if item[0] in order else len(order), item[1]["created"]))
        renamed = {}
        for key, entry in old:
            try:
                async with (self.own if entry["own"] else self.outside).apart():
                    if renewed := await self.reopen(entry):
                        renamed[key] = renewed
            except Exception as e:  # 一个开不回来，别的照开
                print(f"重启后没能开回 {entry.get('name')!r}：{e!r}", file=sys.stderr, flush=True)
        if old:
            await self.sweep_logs()
            write_file(self.order_file, json.dumps([renamed[key] for key in order if key in renamed]).encode())
            print(f"电脑重启过，开回了 {len(renamed)} 个终端", flush=True)

    async def reopen(self, entry):
        tmux = self.own if entry["own"] else self.outside
        commands = [pane["command"] for window in entry["windows"].values() for pane in window["panes"]]
        if entry["own"]:
            log = entry["log"] if re.fullmatch(r"[0-9a-f]{16}", entry["log"]) else None
            if log:
                revive.close_recording(self.logs / log)
            if not await self.create(entry["name"], revive.folder(next(iter(entry["windows"].values()))["panes"][0]["cwd"]), log):
                return None
        else:
            typed = await revive.rebuild(tmux, entry, literal, argument)
            if typed is None:
                return None
            for pane, command in typed:
                if command:
                    task = asyncio.create_task(revive.type_ahead(tmux, pane, command, argument))
                    self.typing.add(task)
                    task.add_done_callback(self.typing.discard)
        session = await tmux.find(entry["name"])
        panes = (await tmux.run("list-panes", "-s", "-t", session["id"], "-F", "#{pane_id}")).split()
        self.waiting |= {(entry["own"], pane): command for pane, command in zip(panes, commands) if command}
        return revive.session_key(entry["own"], session["id"], session["created"])

    def was(self, own, session_id):
        """重启前在跑、现在还没接着跑的程序。"""
        panes = self.watchers[not own].panes or []
        return [name for p in panes if p["session_id"] == session_id and (command := self.waiting.get((own, p["pane_id"])))
                and (name := re.sub(r"\.(js|mjs|cjs)$", "", next((os.path.basename(a) for a in command.split() if not a.startswith("-") and not RUNNERS.fullmatch(os.path.basename(a))), command.split()[0])))]

    async def watch(self, _app):
        await self.revive()
        tasks = [asyncio.create_task(w.run()) for w in self.watchers]
        yield
        for task in tasks:
            task.cancel()
        self.memory.save(time.time())

    def locate(self, address):
        return (self.outside, address[len(OUTSIDE):]) if address.startswith(OUTSIDE) else (self.own, address)

    async def sessions(self):
        own, outside = await asyncio.gather(self.own.sessions(), self.outside.sessions())
        for sessions, watcher, tmux in zip((own, outside), self.watchers, (self.own, self.outside)):
            for s in sessions:
                s["news"] = watcher.news.get(s["id"])
                s["was"] = self.was(tmux is self.own, s["id"])
        attach = ["tmux", "attach", "-t"] if self.outside.socket == "default" else ["tmux", "-L", self.outside.socket, "attach", "-t"]
        commands = await asyncio.to_thread(lambda: [self.last_command(s["log"]) for s in own])
        found = [{**s, "own": True, "last": last} for s, last in zip(own, commands)] + [
            {**s, "name": OUTSIDE + s["name"], "own": False, "attach": shlex.join([*attach, s["name"]])} for s in outside]
        order = read_json(self.order_file, list) or []
        rank = {key: n for n, key in enumerate(order)}
        # 没排过的在后面，按开的先后；t2 在 t10 前面
        return sorted(found, key=lambda s: (not s["own"], rank.get(self.key(s), len(order)), s["created"], len(s["name"]), s["name"]))

    RAN = re.compile(rb"\x1b\]7337;C;[^;\x07]*;[^;\x07]*;([A-Za-z0-9+/=]+)\x07")  # shell.bash 埋的记号
    OVERLAP = 64 * 1024  # 上次读到的末尾可能是半个记号，往回多读一点

    def last_command(self, log):
        """从录像里找最近一条命令，只读上次以后新写的。空格开头、不进历史的命令不在里面。"""
        if not log:
            return ""
        path, offset, command = self.commands.get(log, (None, 0, ""))
        newest = None
        try:
            for segment in sorted((self.logs / log).iterdir(), reverse=True):
                with open(segment, "rb") as file:
                    file.seek(max(0, offset - self.OVERLAP) if segment == path else 0)
                    found = self.RAN.findall(file.read())
                    newest = newest or (segment, file.tell())
                if found:
                    command = base64.b64decode(found[-1]).decode("utf-8", "replace").strip()[:200]
                if found or segment == path:
                    break
        except (OSError, ValueError):  # 刚好换段、刚好删掉，下次再看
            return command
        if newest:
            self.commands[log] = (*newest, command)
        return command

    @staticmethod
    def key(session):
        return revive.session_key(session["own"], session["id"], session["created"])

    async def arrange(self, names):
        keys = {s["name"]: self.key(s) for s in await self.sessions()}
        write_file(self.order_file, json.dumps([keys[name] for name in names if name in keys]).encode())

    async def create(self, name, cwd, log=None):
        """建好返回 True，重名返回 False。log：重启后接着用的旧录像。"""
        fresh, log = not log, log or secrets.token_hex(8)
        (self.logs / log).mkdir(mode=0o700, parents=True, exist_ok=not fresh)
        target = f"={name}:"
        try:
            # 一次交给 tmux，录制才赶得上 shell 的第一个字
            await self.own.run(
                "new-session", "-d", "-E", "-s", literal(name), "-c", cwd, "-x", "120", "-y", "40",
                shlex.join(["exec", BASH, "--rcfile", str(ROOT / "shell.bash"), "-i"]),
                ";", "set-option", "-t", target, "@webterm_log", log,
                ";", "pipe-pane", "-O", "-t", target,
                shlex.join(["exec", sys.executable, "-ISE", str(ROOT / "recorder.py"), str(self.logs / log)]))
        except TmuxError as e:
            if fresh:
                shutil.rmtree(self.logs / log, ignore_errors=True)
            if "duplicate session" in str(e):
                return False
            raise
        if fresh:
            await self.sweep_logs()
        return True

    async def sweep_logs(self):
        """终端没了，它的录像也删掉。"""
        live = {s["log"] for s in await self.own.sessions()}
        for path in self.logs.glob("*"):
            with contextlib.suppress(OSError):
                if path.name not in live and time.time() - path.stat().st_mtime > 60:  # 太新的可能是别的请求正在建
                    shutil.rmtree(path)
                    self.commands.pop(path.name, None)


# ---------- 录像 ----------


class LogWatch:
    """盯着一个录像文件夹：里面有动静，fd 就可读。"""

    IN_MODIFY, IN_CREATE = 0x2, 0x100

    def __init__(self, directory):
        libc = ctypes.CDLL(None, use_errno=True)
        self.fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        if self.fd < 0 or libc.inotify_add_watch(self.fd, os.fsencode(directory), self.IN_MODIFY | self.IN_CREATE) < 0:
            error = ctypes.get_errno()
            self.close()
            raise OSError(error, os.strerror(error))

    def follow(self, path):
        """接下来要读这一段。inotify 盯着文件夹就够了，macOS 上得单独盯它。"""

    def drain(self):
        with contextlib.suppress(BlockingIOError):
            os.read(self.fd, 65536)

    def close(self):
        if self.fd >= 0:
            os.close(self.fd)


if MAC:
    from macos import LogWatch  # noqa: F811


class LogTail:
    """从最近的一段开始读录像，读到头以后等新内容。落后太多就跳到末尾附近，不慢慢追。"""

    REPLAY, BEHIND, RESUME = 1024 * 1024, 1536 * 1024, 256 * 1024
    LIVE, GAP = "live", "gap"

    def __init__(self, directory):
        self.directory = directory
        self.segment, self.offset = self._back(self.REPLAY)
        self.loop, self.changed = asyncio.get_running_loop(), asyncio.Event()
        self.watch = LogWatch(directory)
        self.loop.add_reader(self.watch.fd, self._wake)

    def _wake(self):
        self.watch.drain()
        self.changed.set()

    def close(self):
        self.loop.remove_reader(self.watch.fd)
        self.watch.close()

    def _sizes(self):
        sizes = {}
        for path in sorted(self.directory.iterdir()):
            with contextlib.suppress(FileNotFoundError):  # 刚好被录制那头轮换掉
                sizes[int(path.name)] = path.stat().st_size
        return sizes

    def _back(self, distance):
        """离末尾 distance 字节的位置。"""
        sizes = self._sizes()
        for n in reversed(sizes):
            if distance <= sizes[n]:
                return n, sizes[n] - distance
            distance -= sizes[n]
        return min(sizes, default=0), 0

    def _behind(self):
        sizes = self._sizes()
        return self.segment not in sizes or sum(v for n, v in sizes.items() if n >= self.segment) - self.offset > self.BEHIND

    def _read(self):
        try:
            with open(self.directory / f"{self.segment:08d}", "rb") as f:
                f.seek(self.offset)
                return f.read(65536)
        except FileNotFoundError:
            return b""

    async def items(self):
        """依次给出 bytes（录像内容）、LIVE（历史放完了，一次）、GAP（中间跳过了一截）。"""
        live = False
        while True:
            self.changed.clear()
            if live and self._sizes() and self._behind():
                self.segment, self.offset = self._back(self.RESUME)
                yield self.GAP
            self.watch.follow(self.directory / f"{self.segment:08d}")  # 先盯上再读，读完以后写进来的才不会漏
            following = (self.directory / f"{self.segment + 1:08d}").exists()  # 先看有没有下一段，再读，才不会漏掉这段的结尾
            if data := self._read():
                self.offset += len(data)
                yield data
            elif following:
                self.segment, self.offset = self.segment + 1, 0
            else:
                if not live:
                    live = True
                    yield self.LIVE
                await self.changed.wait()


# ---------- 补全 ----------

BUILTINS = ("alias bg cd command echo eval exec exit export fg hash help history jobs kill popd pushd pwd read set shopt source "
            "test time type ulimit umask unalias unset wait").split()


def history(limit=2000):
    """最近用过的命令，旧的在前，重复的只留最后一次。"""
    try:
        lines = (Path.home() / ".bash_history").read_text(errors="replace").splitlines()
    except OSError:
        return []
    lines = [line for line in lines[-20000:] if line.strip() and not re.fullmatch(r"#\d+", line)]
    return list(dict.fromkeys(reversed(lines)))[:limit][::-1]


def complete(text, cwd):
    """光标前的文字 → (要替换的那一截从哪开始, 候选)。只补命令名和文件名。"""
    word = re.search(r"(?:\\.|[^\s;|&()<>\"'\\=])*$", text)
    typed, start = re.sub(r"\\(.)", r"\1", word[0]), word.start()
    before = re.split(r"[;|&(]", text[:start])[-1].split()
    if text[:start].count('"') % 2 or text[:start].count("'") % 2:
        return start, []
    if "/" not in typed and all(w in ("sudo", "time", "exec", "command", "env", "nohup") or "=" in w for w in before):
        if not typed:
            return start, []
        names = {*BUILTINS}
        for directory in os.environ.get("PATH", "").split(":"):
            with contextlib.suppress(OSError):
                names.update(os.listdir(directory))
        return start, sorted((n for n in names if n.startswith(typed)), key=lambda n: (len(n), n))[:100]
    head, slash, prefix = typed.rpartition("/")
    folder = Path(cwd, os.path.expanduser(head + slash))
    found = []
    with contextlib.suppress(OSError):
        for entry in os.scandir(folder):
            if entry.name.lower().startswith(prefix.lower()) and (prefix.startswith(".") or not entry.name.startswith(".")):
                if entry.is_dir():
                    found.append(entry.name + "/")
                elif not before or before[0] not in ("cd", "pushd", "rmdir"):
                    found.append(entry.name)
    shown = re.sub(r"[^/]*$", "", word[0])  # 目录部分照原样留着，~ 不展开
    return start, [shown + re.sub(r"([^\w./~+:@%,-])", r"\\\1", name) for name in sorted(found, key=str.lower)[:200]]


# ---------- PTY ----------


def clamp_size(cols, rows):
    return max(2, min(cols, 1000)), max(2, min(rows, 500))


class Pty:
    """一个跑在 PTY 里的 tmux 客户端。"""

    @classmethod
    async def spawn(cls, argv, env, size):
        self = cls()
        self.loop = asyncio.get_running_loop()
        self.pending = bytearray()
        self.started = False
        self.fd, slave = os.openpty()
        try:
            self.resize(*size)
            os.set_blocking(self.fd, False)
            if MAC:  # 没有 setsid 命令
                self.proc = await asyncio.create_subprocess_exec(
                    *argv, env=env, stdin=slave, stdout=slave, stderr=slave, preexec_fn=macos.ctty
                )
            else:
                self.proc = await asyncio.create_subprocess_exec(
                    "setsid", "--ctty", *argv, env=env, stdin=slave, stdout=slave, stderr=slave
                )
        except BaseException:
            os.close(self.fd)
            raise
        finally:
            os.close(slave)
        return self

    def resize(self, cols, rows):
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    async def read(self):
        """下一段输出；b"" 表示 tmux 客户端走了。"""
        while True:
            ready = self.loop.create_future()
            self.loop.add_reader(self.fd, lambda: ready.done() or ready.set_result(None))
            try:
                await ready
            finally:
                self.loop.remove_reader(self.fd)
            try:
                data = os.read(self.fd, 65536)
            except BlockingIOError:
                continue
            except OSError:
                return b""
            self.started = True
            self._flush()
            return data

    def write(self, data):
        self.pending += data
        self._flush()

    def _flush(self):
        # tmux 有输出了才说明它已经把 PTY 切成 raw；在那之前写进去的会被行缓冲截断
        if not self.started:
            return
        try:
            while self.pending:
                del self.pending[: os.write(self.fd, self.pending[:65536])]
            self.loop.remove_writer(self.fd)
        except BlockingIOError:
            self.loop.add_writer(self.fd, self._flush)
        except OSError:
            self.pending.clear()
            self.loop.remove_writer(self.fd)

    async def close(self):
        self.loop.remove_writer(self.fd)
        os.close(self.fd)  # 内核随即给 tmux 客户端发 SIGHUP，会话本身不受影响
        try:
            await asyncio.wait_for(self.proc.wait(), 2)
        except TimeoutError:
            self.proc.kill()
            await self.proc.wait()


class FlowGate:
    """记着浏览器还没确认的字节数，太多就关门。"""

    def __init__(self):
        self.unacked = 0
        self.open = asyncio.Event()
        self.open.set()

    def sent(self, n):
        self.unacked += n
        if self.unacked > PAUSE:
            self.open.clear()

    def acked(self, n):
        self.unacked = max(0, self.unacked - n)
        if self.unacked < RESUME:
            self.open.set()


# ---------- 看文件 ----------

LIST_MAX, COUNT_MAX, COUNT_SECONDS = 2000, 1000, 0.3  # 一个文件夹最多列几项；子文件夹最多数到几、一共最多数多久
DIRS_MAX = 300  # 一次最多问几个文件夹
TEXT_MAX, IMAGE_MAX = 512 * 1024, 10 * 1024 * 1024
IMAGES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp",
          ".avif": "image/avif", ".bmp": "image/bmp", ".ico": "image/x-icon", ".svg": "image/svg+xml"}


def why(error):
    if isinstance(error, PermissionError):
        return say("没有权限", "No permission")
    if isinstance(error, (FileNotFoundError, NotADirectoryError)):
        return say("已经不在了", "No longer there")
    if isinstance(error, FileExistsError):
        return say("已经有同名的了", "That name is already taken")
    reason = getattr(error, "strerror", None) or error
    return say(f"不行：{reason}", f"Failed: {reason}")


def count_items(path):
    """里面有几项：[平常的, 点开头的]。看不了就 None。"""
    counts = [0, 0]
    try:
        with os.scandir(path) as entries:
            for entry in entries:
                counts[entry.name.startswith(".")] += 1
                if sum(counts) >= COUNT_MAX:
                    break
    except OSError:
        return None
    return counts


def list_dir(path, deadline):
    try:
        with os.scandir(path) as found:
            entries = [(not entry.is_dir(), entry.name.startswith("."), entry.name.lower(), entry) for entry in found]
    except (OSError, ValueError) as e:  # ValueError：路径里有 NUL
        return {"error": why(e)}
    entries.sort(key=lambda item: item[:3])
    items = []
    for is_file, _, _, entry in entries[:LIST_MAX]:
        try:
            info = entry.stat()
        except OSError:  # 断掉的链接
            info = None
        item = {"name": entry.name, "dir": not is_file, "link": entry.is_symlink(), "mtime": info and int(info.st_mtime)}
        if not is_file:
            item["items"] = count_items(entry.path) if time.monotonic() < deadline else None
        else:
            item["size"] = info and info.st_size
        items.append(item)
    return {"items": items, "more": max(0, len(entries) - LIST_MAX)}


def list_dirs(paths):
    deadline = time.monotonic() + COUNT_SECONDS
    return {path: list_dir(path, deadline) for path in paths}


def decode(data, cut):
    """文件内容 → 文字；不是文字就 None。cut：后面还有，结尾可能是半个字。"""
    if b"\0" in data[:8192]:
        return None
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return codecs.getincrementaldecoder(encoding)().decode(data, final=not cut)
        except UnicodeDecodeError:
            pass
    return data.decode("utf-8", "replace")


def text_style(data):
    """改完要照旧存回去：(编码, 换行)。存回去会走样的就 None，只给看。"""
    for encoding in ("utf-8-sig" if data.startswith(codecs.BOM_UTF8) else "utf-8", "gb18030"):
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        lone = text.replace("\r\n", "")
        if "\0" in text or text.encode(encoding) != data or "\r" in lone or ("\r\n" in text and "\n" in lone):
            return None
        return encoding, "\r\n" if "\r\n" in text else "\n"
    return None


def open_file(path):
    # NONBLOCK：万一是管道，打开时不会一直等
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC)
    return fd, os.fstat(fd)


def read_file(path):
    fd, info = open_file(path)
    if not stat.S_ISREG(info.st_mode):
        os.close(fd)
        return {"kind": "other", "size": None}
    with open(fd, "rb") as file:
        about = {"size": info.st_size, "mtime": info.st_mtime}
        mime = IMAGES.get(os.path.splitext(path)[1].lower())
        if mime and info.st_size <= IMAGE_MAX:
            return {**about, "kind": "image", "mime": mime, "data": base64.b64encode(file.read(IMAGE_MAX)).decode()}
        data = file.read(TEXT_MAX + 1)  # /proc 里的文件大小写着 0，所以看读到了多少
        cut = len(data) > TEXT_MAX
        text = decode(data[:TEXT_MAX], cut)
        return {**about, "kind": "other"} if text is None else {
            **about, "kind": "text", "text": text, "cut": cut,
            "version": hashlib.sha256(data).hexdigest() if not cut and os.access(path, os.W_OK) and text_style(data) else None}  # 有它才能改


def extra_attributes(path):
    """文件上额外的属性（ACL、标签这些）。换成新文件会丢掉它们。"""
    return macos.extra_attributes(path) if MAC else os.listxattr(path)


class Changed(Exception):
    pass


def save_file(path, text, version):
    """version 是打开时看到的那份。编码、换行、权限都不变；中途断电也不会剩半个文件。"""
    path = os.path.realpath(path)
    fd, info = open_file(path)
    with open(fd, "rb") as file:
        data = file.read(TEXT_MAX + 1) if stat.S_ISREG(info.st_mode) else b"\0"
    style = text_style(data) if len(data) <= TEXT_MAX else None
    if not style:
        raise OSError(errno.EINVAL, say("这个文件在这里改不了", "This file cannot be edited here"))
    if not os.access(path, os.W_OK):
        raise PermissionError
    if hashlib.sha256(data).hexdigest() != version:
        raise Changed
    data = text.replace("\n", style[1]).encode(style[0])
    if len(data) > TEXT_MAX:
        raise OSError(errno.EFBIG, say("太大了，最多 512 KB", "Too large, the limit is 512 KB"))
    folder, name = os.path.split(path)
    # 换成新文件最稳，但硬链接、别人的文件、带特殊属性的，换了就不是原来那个，只能就地写
    if info.st_nlink == 1 and info.st_uid == os.geteuid() and not extra_attributes(path) and os.access(folder, os.W_OK):
        draft = os.path.join(folder, f".{name[:80]}.{secrets.token_hex(4)}.webterm")
        try:
            with open(draft, "xb") as file:
                file.write(data)
                file.flush()
                os.fchown(file.fileno(), -1, info.st_gid)
                os.fchmod(file.fileno(), stat.S_IMODE(info.st_mode))
                os.fsync(file.fileno())
            os.replace(draft, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(draft)
            raise
    else:
        with open(path, "r+b") as file:
            file.write(data)
            file.truncate()
            file.flush()
            os.fsync(file.fileno())
    info = os.stat(path)
    return {"version": hashlib.sha256(data).hexdigest(), "size": info.st_size, "mtime": info.st_mtime}


def new_file(folder, name):
    """在 folder 里建一个新文件，返回 (打开的文件, 路径)。重名就加 (1)、(2)，从不覆盖。"""
    stem, ext = os.path.splitext(name)
    for n in itertools.count():
        path = os.path.join(folder, f"{stem} ({n}){ext}" if n else name)
        with contextlib.suppress(FileExistsError):
            return open(path, "xb"), path


# 删除就是挪进系统的回收站，桌面上的文件管理器也认得。规矩见 freedesktop.org 的 Trash 规范：
# files/ 里放东西，info/ 里记着原来在哪。挪动不能跨盘，所以别的盘用那个盘最上层的 .Trash-用户号


def trash_for(path):
    """返回 (回收站, 里面记的路径从哪算起)。"""
    disk = os.lstat(path).st_dev
    home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "Trash"
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    if home.stat().st_dev == disk:
        return home, "/"
    top = os.path.dirname(path)
    while top != "/" and os.lstat(os.path.dirname(top)).st_dev == disk:
        top = os.path.dirname(top)
    trash = Path(top, f".Trash-{os.getuid()}")
    trash.mkdir(mode=0o700, exist_ok=True)
    return trash, top


def move_to_trash(path):
    """返回它在回收站里的路径。"""
    path = os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))  # 链接本身不跟过去
    trash, top = trash_for(path)
    if Path(path).is_relative_to(os.path.realpath(trash)):
        raise OSError(errno.EINVAL, say("它已经在回收站里了", "It is already in the trash"))
    for folder in ("files", "info"):
        (trash / folder).mkdir(mode=0o700, exist_ok=True)
    about = f"[Trash Info]\nPath={quote(os.fsencode(os.path.relpath(path, top) if top != '/' else path))}\nDeletionDate={time.strftime('%Y-%m-%dT%H:%M:%S')}\n"
    stem, ext = os.path.splitext(os.path.basename(path))
    for n in itertools.count(1):
        kept = trash / "files" / (f"{stem}.{n}{ext}" if n > 1 else stem + ext)
        info = trash / "info" / f"{kept.name}.trashinfo"
        with contextlib.suppress(FileExistsError):
            info.touch(mode=0o600, exist_ok=False)  # 先占住名字
            if not os.path.lexists(kept):
                break
            info.unlink()
    try:
        info.write_text(about)
        os.rename(path, kept)
    except BaseException:
        info.unlink()
        raise
    return str(kept)


def restore(kept):
    """放回原来的地方。那里已经有同名的就不动。"""
    kept = Path(kept)
    trash = kept.parent.parent
    info = trash / "info" / f"{kept.name}.trashinfo"
    path = os.fsdecode(unquote_to_bytes(re.search(r"^Path=(.+)$", info.read_text(), re.M)[1]))
    path = os.path.join(trash.parent, path)  # 本来就是绝对路径的不受影响
    if os.path.lexists(path):
        raise FileExistsError
    os.rename(kept, path)
    info.unlink()


# ---------- 接口 ----------


def query_int(request, key, default):
    try:
        return int(request.query[key])
    except (KeyError, ValueError):
        return default


async def pump_screen(ws, pty, gate, tmux, session, tag=b""):
    try:
        while data := await pty.read():
            gate.sent(len(data))
            await ws.send_bytes(tag + data)
            await gate.open.wait()
        alive = any(s["id"] == session["id"] for s in await tmux.sessions())
        code = CLOSE_DETACHED if alive else CLOSE_ENDED
    except (ConnectionError, TmuxError):
        code = 1011  # 页面会重连，重连时再弄清会话还在不在
    await ws.close(code=code)


async def pump_log(ws, tail, gate, tag):
    try:
        async for item in tail.items():
            if isinstance(item, str):
                await ws.send_str(item)
            else:
                gate.sent(len(item))
                await ws.send_bytes(tag + item)
                await gate.open.wait()
    except ConnectionError:
        pass
    except OSError as e:
        print(f"读录像出错，让页面重连：{e!r}", file=sys.stderr, flush=True)
        await ws.close(code=1011)


def handle_control(text, pty, gate):
    try:
        message = json.loads(text)
    except ValueError:
        return
    match message:
        case {"type": "resize", "cols": int(cols), "rows": int(rows)}:
            pty.resize(*clamp_size(cols, rows))
        case {"type": "ack", "bytes": int(n)} if n > 0:
            gate.acked(n)


async def terminal(request):
    """接上一个终端。view=cards 时多送一路录像，两路用首字节区分：0 是屏幕，1 是录像。"""
    engine = request.app[ENGINE]
    tmux, name = engine.locate(request.query.get("session", ""))
    session = await tmux.find(name)
    ws = web.WebSocketResponse(heartbeat=HEARTBEAT, compress=False)
    await ws.prepare(request)
    if session is None:
        await ws.close(code=CLOSE_MISSING)
        return ws

    cards = request.query.get("view") == "cards" and tmux is engine.own and session["log"]
    size = clamp_size(query_int(request, "cols", 80), query_int(request, "rows", 24))
    pty = await Pty.spawn(tmux.attach_argv(session["id"]), tmux.env, size)
    gate, tail = FlowGate(), None
    request.app[SOCKETS].add(ws)
    pumps = []
    try:
        pumps.append(asyncio.create_task(pump_screen(ws, pty, gate, tmux, session, b"\0" if cards else b"")))
        if cards:
            tail = LogTail(engine.logs / session["log"])
            pumps.append(asyncio.create_task(pump_log(ws, tail, gate, b"\1")))
        async for msg in ws:
            if msg.type == WSMsgType.BINARY:
                pty.write(msg.data)
            elif msg.type == WSMsgType.TEXT:
                handle_control(msg.data, pty, gate)
    finally:
        for task in pumps:
            task.cancel()
        await asyncio.gather(*pumps, return_exceptions=True)
        if tail:
            tail.close()
        await pty.close()
    return ws


async def close_terminals(app):
    # 不主动关的话，退出要干等所有长连接超时；页面收到 1001 会自己重连
    await asyncio.gather(*(ws.close(code=1001) for ws in list(app[SOCKETS])))


async def list_sessions(request):
    return web.json_response(await request.app[ENGINE].sessions())


async def auto_name(engine, use):
    """挑一个没人用的 t1、t2…。use(名字) 返回真才算用上了。"""
    taken = {s["name"] for s in await engine.own.sessions()}
    for n in itertools.count(1):
        if f"t{n}" not in taken and await use(f"t{n}"):
            return f"t{n}"


async def create_session(request):
    engine = request.app[ENGINE]
    try:
        body = json.loads(await request.read() or b"{}")
        name, cwd = body.get("name"), body.get("cwd")
    except (ValueError, AttributeError):
        raise web.HTTPBadRequest(text=say("请求体要是 JSON 对象", "The body must be a JSON object"))
    cwd = os.path.expanduser(cwd) if isinstance(cwd, str) else ""
    if not (os.path.isabs(cwd) and "\0" not in cwd and os.path.isdir(cwd)):
        cwd = str(Path.home())
    if name is None:
        name = await auto_name(engine, lambda name: engine.create(name, cwd))
    elif not isinstance(name, str) or not name or clean_name(name) != name:
        raise web.HTTPBadRequest(text=say("这个名字 tmux 用不了", "tmux cannot use this name"))
    elif not await engine.create(name, cwd):
        raise web.HTTPConflict(text=say(f"终端 {name} 已经有了", f"Terminal {name} already exists"))
    return web.json_response({"name": name}, status=201)


async def rename_session(request):
    """名字就是 tmux 会话的名字。自己的终端给空的，就回到自动的名字。"""
    wanted = await body_of(request, "name", lambda v: isinstance(v, str))
    engine = request.app[ENGINE]
    tmux, old = engine.locate(request.match_info["name"])
    session = await tmux.find(old)
    if session is None:
        raise web.HTTPNotFound(text=say("这个终端不在了", "This terminal is gone"))
    name = clean_name(wanted)
    if name:
        name = await tmux.rename(session, name)
        if name is None:
            raise web.HTTPConflict(text=say(f"已经有一个叫「{clean_name(wanted)}」的了，换个名字", f"“{clean_name(wanted)}” is taken, try another name"))
    elif tmux is engine.own and not wanted.strip():
        name = await auto_name(engine, lambda name: tmux.rename(session, name))
    else:
        raise web.HTTPBadRequest(text=say("这个名字 tmux 用不了，换一个", "tmux cannot use this name, try another"))
    return web.json_response({"name": name if tmux is engine.own else OUTSIDE + name})


async def arrange_sessions(request):
    names = await body_of(request, "names", lambda v: isinstance(v, list) and all(isinstance(name, str) for name in v))
    await request.app[ENGINE].arrange(names)
    return web.Response(status=204)


async def kill_session(request):
    engine = request.app[ENGINE]
    tmux, name = engine.locate(request.match_info["name"])
    if session := await tmux.find(name):
        await tmux.kill(name)
        engine.memory.forget(revive.session_key(tmux is engine.own, session["id"], session["created"]))
    return web.Response(status=204)


async def change_panes(request):
    """你自己 tmux 里正开着的那个窗口：加一格、关掉一格、全部分匀。"""
    try:
        body = json.loads(await request.read())
        address, act, sure = body["session"], body["do"], body.get("pane")
        if not isinstance(address, str) or not address.startswith(OUTSIDE) or act not in ("add", "close", "even") or not (sure is None or isinstance(sure, str)):
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError):
        raise web.HTTPBadRequest(text=say("要有 tmux 会话的名字，和 add、close、even 里的一个", "A tmux session and one of add, close or even are needed"))
    tmux, name = request.app[ENGINE].locate(address)
    session = await tmux.find(name)
    if session is None:
        raise web.HTTPNotFound(text=say("这个终端不在了", "This terminal is gone"))
    try:
        if act == "close":
            return web.json_response(await tmux.close_pane(session, sure))
        await (tmux.add_pane(session) if act == "add" else tmux.even_panes(f"{session['id']}:"))
    except TmuxError as e:
        if "no space" in str(e):
            raise web.HTTPConflict(text=say("太窄了，放不下再多一格", "There is no room for another pane"))
        raise
    return web.json_response({})


async def change_window(request):
    """你自己 tmux 里的窗口：换到第几号、下一个、上一个、新建。"""
    try:
        body = json.loads(await request.read())
        address, act, index = body["session"], body["do"], body.get("index")
        if not isinstance(address, str) or not address.startswith(OUTSIDE) or act not in ("go", "next", "previous", "add") or (act == "go" and (type(index) is not int or not 0 <= index <= 9)):
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError):
        raise web.HTTPBadRequest(text=say("要有 tmux 会话的名字，和 go、next、previous、add 里的一个", "A tmux session and one of go, next, previous or add are needed"))
    tmux, name = request.app[ENGINE].locate(address)
    session = await tmux.find(name)
    if session is None:
        raise web.HTTPNotFound(text=say("这个终端不在了", "This terminal is gone"))
    return web.json_response(await tmux.go_window(session, act, index))


async def get_history(request):
    return web.json_response(await asyncio.to_thread(history))


async def get_completions(request):
    session = await request.app[ENGINE].own.find(request.query.get("session", ""))
    cwd = session["cwd"] if session else str(Path.home())
    start, items = await asyncio.to_thread(complete, request.query.get("text", ""), cwd)
    return web.json_response({"start": start, "items": items})


async def body_of(request, key, check):
    try:
        value = json.loads(await request.read())[key]
    except (ValueError, KeyError, TypeError):
        value = None
    if not check(value):
        raise web.HTTPBadRequest(text=say(f"{key} 不对", f"Bad {key}"))
    return value


def is_path(value):
    return isinstance(value, str) and os.path.isabs(value)


def is_file_name(value):
    return isinstance(value, str) and value not in ("", ".", "..") and not re.search(r"[/\0]", value)


# 看文件用 POST：这样 Origin 也要对得上。内容只装在 JSON 里给，不让浏览器把它当网页打开，不然你文件里的脚本就能操作终端
async def show_dirs(request):
    paths = await body_of(request, "paths", lambda v: isinstance(v, list) and len(v) <= DIRS_MAX and all(map(is_path, v)))
    return web.json_response(await asyncio.to_thread(list_dirs, paths))


async def show_file(request):
    path = await body_of(request, "path", is_path)
    try:
        return web.json_response(await asyncio.to_thread(read_file, path))
    except (OSError, ValueError) as e:
        raise web.HTTPNotFound(text=why(e))


async def write_text(request):
    try:
        body = json.loads(await request.read())
        path, text, version = body["path"], body["text"], body["version"]
        if not (is_path(path) and isinstance(text, str) and isinstance(version, str)):
            raise ValueError
        text.encode()
    except (ValueError, KeyError, TypeError):
        raise web.HTTPBadRequest(text=say("要有 path、text 和 version", "path, text and version are needed"))
    try:
        return web.json_response(await asyncio.to_thread(save_file, path, text, version))
    except Changed:
        raise web.HTTPPreconditionFailed(text=say("这个文件在别处改过了", "This file was changed elsewhere"))
    except (OSError, ValueError) as e:
        raise web.HTTPConflict(text=why(e))


async def send_file(path, response, request):
    fd, info = await asyncio.to_thread(open_file, path)
    with open(fd, "rb") as file:
        if not stat.S_ISREG(info.st_mode):
            raise OSError(errno.EINVAL, say("这不是普通的文件", "Not a regular file"))
        response.content_length = left = info.st_size
        await response.prepare(request)
        while left and (chunk := await asyncio.to_thread(file.read, min(left, 1 << 20))):
            await response.write(chunk)
            left -= len(chunk)
    return not left


async def send_folder(path, response, request):
    os.listdir(path)  # 看不了的话，现在就说
    tar = await asyncio.create_subprocess_exec("tar", "-czf", "-", "-C", os.path.dirname(path), "--", os.path.basename(path),
                                               stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                                               env={**os.environ, "COPYFILE_DISABLE": "1"})  # 不然 macOS 会往包里塞 ._ 开头的小文件
    try:
        await response.prepare(request)
        while chunk := await tar.stdout.read(1 << 18):
            await response.write(chunk)
        return await tar.wait() < (1 if MAC else 2)  # GNU tar：1 是打包的时候有文件在变，不要紧；2 是有东西读不了。macOS 的读不了也是 1
    finally:
        if tar.returncode is None:
            tar.kill()


async def download(request):
    """页面用表单来要，这样 Origin 也要对得上。总是当附件存下来，不在浏览器里打开。文件夹边打包边传。"""
    try:
        path = json.loads((await request.post())["path"])
    except (ValueError, KeyError, TypeError):
        path = None
    if not is_path(path) or not is_file_name(os.path.basename(path)) or "\0" in path:
        raise web.HTTPBadRequest(text=say("路径不对", "Bad path"))
    folder = os.path.isdir(path)
    name = quote(os.fsencode(os.path.basename(path) + (".tar.gz" if folder else "")), safe="")
    response = web.StreamResponse(headers={"Content-Type": "application/octet-stream", "X-Content-Type-Options": "nosniff",
                                           "Content-Disposition": f"attachment; filename*=UTF-8''{name}"})
    try:
        complete = await (send_folder(os.path.realpath(path), response, request) if folder else send_file(path, response, request))
    except OSError as e:
        if response.prepared:  # 对方不要了
            raise
        raise web.HTTPNotFound(text=why(e))
    if not complete:  # 少了东西就断开，让浏览器说没下完，不能悄悄给一份不全的
        request.transport.abort()
    return response


async def make_folder(request):
    folder = await body_of(request, "dir", is_path)
    name = await body_of(request, "name", is_file_name)
    path = os.path.join(folder, name)
    try:
        await asyncio.to_thread(os.mkdir, path)
    except (OSError, ValueError) as e:
        raise web.HTTPConflict(text=why(e))
    return web.json_response({"path": path}, status=201)


async def trash_path(request):
    path = await body_of(request, "path", lambda v: is_path(v) and is_file_name(os.path.basename(v)) and "\0" not in v)
    try:
        return web.json_response({"kept": await asyncio.to_thread(move_to_trash, path)})
    except OSError as e:
        raise web.HTTPConflict(text=why(e))


async def restore_path(request):
    kept = await body_of(request, "kept", lambda v: is_path(v) and "\0" not in v and os.path.basename(os.path.dirname(v)) == "files")
    try:
        await asyncio.to_thread(restore, kept)
    except OSError as e:
        raise web.HTTPConflict(text=why(e))
    return web.Response(status=204)


async def upload(request):
    """文件内容就是请求体，边收边写。传到一半断了，写了一半的删掉。"""
    folder, name = request.query.get("dir", ""), request.query.get("name", "")
    if not os.path.isabs(folder) or "\0" in folder or not is_file_name(name):
        raise web.HTTPBadRequest(text=say("文件名或文件夹不对", "Bad file name or folder"))
    try:
        file, path = await asyncio.to_thread(new_file, folder, name)
        try:
            with file:
                async for chunk in request.content.iter_chunked(1 << 20):
                    await asyncio.to_thread(file.write, chunk)
        except BaseException:
            os.unlink(path)
            raise
    except OSError as e:
        raise web.HTTPConflict(text=why(e))
    return web.json_response({"path": path}, status=201)


async def search(request):
    text = await body_of(request, "text", lambda v: isinstance(v, str) and len(v) <= 200 and v.isprintable())
    step = await body_of(request, "step", lambda v: v in ("new", "older", "newer", "stop"))
    address = await body_of(request, "session", lambda v: isinstance(v, str))
    tmux, name = request.app[ENGINE].locate(address)
    turn = await body_of(request, "turn", lambda v: isinstance(v, bool))
    session = await tmux.find(name)
    if session is None:
        raise web.HTTPNotFound(text=say("这个终端不在了", "This terminal is gone"))
    return web.json_response({"count": await tmux.search(session, text, step, turn) if text or step == "stop" else 0})


def get_saved(name):
    async def get(request):
        return web.json_response(read_json(request.app[STATE_DIR] / f"{name}.json", dict))
    return get


def put_saved(name):
    async def put(request):
        raw = await request.read()
        try:
            valid = isinstance(json.loads(raw), dict)
        except ValueError:
            valid = False
        if not valid:
            raise web.HTTPBadRequest(text=say("要是 JSON 对象", "Must be a JSON object"))
        write_file(request.app[STATE_DIR] / f"{name}.json", raw)
        return web.Response(status=204)
    return put


async def show_notes(request):
    board, turn = request.app[NOTES]
    async with turn:
        found = await asyncio.to_thread(board.list)
        same = request.query.get("mark") == board.mark
        return web.json_response({"mark": board.mark} if same else {"mark": board.mark, "notes": found})


async def put_note(request):
    board, turn = request.app[NOTES]
    async with turn:
        was = board.mark
        try:
            note = await asyncio.to_thread(board.put, request.match_info["key"], json.loads(await request.read()))
        except (ValueError, KeyError, TypeError):
            raise web.HTTPBadRequest(text=say("这条白板存不了，最多 512 KB", "This note cannot be saved. The limit is 512 KB"))
        except notes.Stale:
            raise web.HTTPPreconditionFailed(text=say("这条白板在别的设备上改过了", "This note was changed on another device"))
        except OSError as e:
            raise web.HTTPConflict(text=why(e))
        return web.json_response({**{key: note[key] for key in ("rev", "updated", "deleted")}, "was": was, "mark": board.mark})


async def remove_note(request):
    board, turn = request.app[NOTES]
    async with turn:
        try:
            await asyncio.to_thread(board.remove, request.match_info["key"])
        except ValueError:
            raise web.HTTPConflict(text=say("要先删到「最近删除」里", "Delete it first, then remove it for good"))
    return web.Response(status=204)


async def show_monitor(request):
    try:
        since = float(request.query.get("since", 0))
    except ValueError:
        raise web.HTTPBadRequest(text=say("since 要是一个时间", "since must be a time"))
    return web.json_response(await request.app[MONITOR].full(since))


async def show_load(request):
    return web.json_response(await request.app[MONITOR].brief(fresh="idle" not in request.query))


async def index(request):
    return web.FileResponse(ROOT / "static" / "index.html")


@web.middleware
async def tmux_errors(request, handler):
    try:
        return await handler(request)
    except TmuxError as e:
        raise web.HTTPInternalServerError(text=say(f"tmux 出错：{e}", f"tmux error: {e}"))


def make_app(own_socket, outside_socket, state_dir, gate=None):
    app = web.Application(middlewares=[language, guard, tmux_errors], client_max_size=LAYOUT_MAX)
    app[ENGINE] = Engine(own_socket, outside_socket, state_dir)
    app[STATE_DIR] = state_dir
    app[LOGIN] = gate
    app[NOTES] = notes.Notes(state_dir / "notes"), asyncio.Lock()
    app[SOCKETS] = weakref.WeakSet()
    app.cleanup_ctx.append(app[ENGINE].watch)
    app[MONITOR] = sysmon.Monitor()
    app.cleanup_ctx.append(app[MONITOR].keep)
    app.on_response_prepare.append(response_headers)
    app.on_shutdown.append(close_terminals)
    app.router.add_get("/", index)
    if getattr(gate, "page", None):
        app.router.add_get(gate.page, login_page)
        app.router.add_post(gate.page, log_in)
    app.router.add_static("/static", ROOT / "static")
    app.router.add_get("/api/sessions", list_sessions)
    app.router.add_post("/api/sessions", create_session)
    app.router.add_patch("/api/sessions/{name:.+}", rename_session)
    app.router.add_delete("/api/sessions/{name:.+}", kill_session)
    app.router.add_get("/api/history", get_history)
    app.router.add_get("/api/complete", get_completions)
    app.router.add_post("/api/dirs", show_dirs)
    app.router.add_post("/api/file", show_file)
    app.router.add_post("/api/save", write_text)
    app.router.add_post("/api/upload", upload)
    app.router.add_post("/api/download", download)
    app.router.add_post("/api/mkdir", make_folder)
    app.router.add_post("/api/trash", trash_path)
    app.router.add_post("/api/restore", restore_path)
    app.router.add_put("/api/order", arrange_sessions)
    app.router.add_post("/api/search", search)
    app.router.add_post("/api/panes", change_panes)
    app.router.add_post("/api/windows", change_window)
    app.router.add_get("/api/notes", show_notes)
    app.router.add_put("/api/notes/{key}", put_note)
    app.router.add_delete("/api/notes/{key}", remove_note)
    app.router.add_get("/api/monitor", show_monitor)
    app.router.add_get("/api/load", show_load)
    app.router.add_get("/api/access", show_access)
    app.router.add_post("/api/password", change_password)
    for name in ("layout", "prefs", "snippets"):  # 布局；公用的设置；常用命令
        app.router.add_get(f"/api/{name}", get_saved(name))
        app.router.add_put(f"/api/{name}", put_saved(name))
    app.router.add_get("/ws", terminal)
    return app


def choose_login(args):
    if not args.lan:
        return None
    if args.login == "none":
        return login.Nobody(args.state_dir)
    return login.PortBoard(sso) if sso and args.login != "password" else login.Password(args.state_dir)


def welcome(args, gate):
    """告诉你怎么打开。密码只在生成的这一次看得到。"""
    fresh = gate and gate.ensure()
    print(say("WebTerm 的地址：", "Open WebTerm at:"))
    print(f"  http://127.0.0.1:{args.port}/   " + say("（这台机器自己）", "(this machine)"))
    for address in login.own_tailnet():
        print(f"  http://{address}:{args.port}/   " + say("(Tailscale，不用密码)", "(Tailscale, no password)"))
    for address in login.addresses() if gate else ():
        tail = ipaddress.ip_address(address) in TAILNET
        if gate.tailnet or not tail:
            print(f"  https://{address}:{args.port}/" + ("   (Tailscale)" if tail else ""))
    if fresh:
        print(say(f"\n密码：{fresh}\n只显示这一次。想换就运行 python3 server.py --password", f"\nPassword: {fresh}\nIt is shown only once. To change it, run python3 server.py --password"))
    if isinstance(gate, login.Nobody):
        print(say("\n⚠ 没有密码：能连到这个端口的人，都能用你的账号执行任何命令。", "\n⚠ No password: anyone who can reach this port can run any command as you."))
    if gate:
        print(say("\n证书是自己签的，浏览器第一次会警告，选择继续就行。", "\nThe certificate is self-signed, so the browser warns you the first time. Choose to continue."))
    else:
        print(say("\n想从别的电脑打开，加上 --lan", "\nTo open it from other computers, add --lan"))
    sys.stdout.flush()


def new_password(state_dir):
    ask = getpass.getpass if sys.stdin.isatty() else lambda _: sys.stdin.readline().rstrip("\n")
    password = ask(say("新密码（直接回车就替你生成一个）：", "New password (press Enter to generate one): "))
    gate = login.Password(state_dir)
    if not password:
        gate.file.unlink(missing_ok=True)
        print(say("新密码：", "New password: ") + gate.ensure())
    elif len(password) < login.PASSWORD_MIN:
        sys.exit(say(f"至少 {login.PASSWORD_MIN} 个字符", f"Use at least {login.PASSWORD_MIN} characters"))
    elif sys.stdin.isatty() and ask(say("再输一次：", "Again: ")) != password:
        sys.exit(say("两次不一样，没有改", "They do not match. Nothing was changed"))
    else:
        gate.set(password)
    print(say("换好了，所有设备都要重新登录。", "Done. Every device has to log in again."))


async def serve(args, gate):
    runner = web.AppRunner(make_app(args.tmux_socket, args.outside_socket, args.state_dir, gate), access_log=None, shutdown_timeout=3)
    await runner.setup()
    loop, stop = asyncio.get_running_loop(), asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    lan = None
    try:
        if gate:
            context, sock = gate.ssl_context(), lan_socket(args.port)
            lan = asyncio.create_task(lan_accept(sock, runner.server, context, gate.tailnet))
        # tailnet 的流量由本用户的 tailscaled 从回环转进来
        await web.TCPSite(runner, "127.0.0.1", args.port, reuse_port=args.lan).start()
        await stop.wait()
    finally:
        if lan:
            lan.cancel()
            sock.close()
        await runner.cleanup()


def main():
    parser = argparse.ArgumentParser(description="WebTerm: terminals in your browser. README.md covers usage and security.")
    parser.add_argument("--port", type=int, default=8822)
    parser.add_argument("--lan", action="store_true", help="also open it to other computers, at every address of this machine (https, with a password)")
    parser.add_argument("--login", choices=("password", "portboard", "none"), help="how other computers log in; the default is a password, or Port Board if ../portboard exists")
    parser.add_argument("--password", action="store_true", help="set a new password and exit")
    parser.add_argument("--check", action="store_true", help="print the addresses, and the password the first time, then exit")
    parser.add_argument("--tmux-socket", default="webterm", help="tmux -L name for WebTerm's own terminals")
    parser.add_argument("--outside-socket", default="default", help="tmux -L name of the tmux you use yourself")
    parser.add_argument("--state-dir", type=Path, default=ROOT / "state")
    args = parser.parse_args()
    if args.login == "portboard" and not sso:
        parser.error("../portboard/sso.py was not found")
    if args.login and not args.lan:
        parser.error("--login only matters together with --lan")
    CHINESE.set((os.environ.get("LC_ALL") or os.environ.get("LANG", "")).startswith("zh"))
    args.state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    if args.password:
        return new_password(args.state_dir)
    gate = choose_login(args)
    if gate and not shutil.which("openssl"):
        parser.error("--lan needs the openssl command to make a certificate")
    welcome(args, gate)
    if not args.check:
        asyncio.run(serve(args, gate))


if __name__ == "__main__":
    main()
