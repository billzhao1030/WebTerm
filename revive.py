"""电脑重启以后，把终端照原样开回来：名字、文件夹、窗口和分格，还有当时在跑什么。

平时看守每看一次就记一次（内容变了才写盘）。服务启动时，记着的是上一次开机的事，就照着重开。
自己的终端接着用原来的录像，以前的输出还在；你自己 tmux 里的，把当时的命令打在提示符后面，不替你按回车。
"""

import asyncio
import json
import os
import re
import shlex
import sys
import time
from pathlib import Path

BOOT = Path("/proc/sys/kernel/random/boot_id")


def boot_id():
    if sys.platform == "darwin":
        import macos
        return macos.boot_id()
    return BOOT.read_text().strip()

GRACE = 30  # 秒。关机时 tmux 会比我们先走一步，所以刚不见的先留着；你在网页上关掉的马上就忘
EVERY = 10  # 最多这么久写一次盘
FIELDS = ("session_id", "session_created", "@webterm_log", "session_name", "window_id", "window_active", "automatic-rename", "window_layout",
          "window_width", "window_height", "window_name", "pane_id", "pane_active", "pane_pid", "pane_current_path")
FORMAT = "\t".join("#{%s}" % field for field in FIELDS)
MARK = b"\x1b]7337;"


def parse(out):
    return [dict(zip(FIELDS, line.split("\t", len(FIELDS) - 1))) for line in out.splitlines() if line.count("\t") >= len(FIELDS) - 1]


def entries(own, panes, commands):
    """list-panes 的结果 → {会话的 key: 要记的}。commands：窗格 → 在跑的命令。"""
    found = {}
    for p in panes:
        entry = found.setdefault(session_key(own, p["session_id"], p["session_created"]), {
            "own": own, "name": p["session_name"], "created": int(p["session_created"]), "log": p["@webterm_log"], "windows": {}})
        window = entry["windows"].setdefault(p["window_id"], {
            "name": "" if p["automatic-rename"] == "1" else p["window_name"], "layout": p["window_layout"], "active": p["window_active"] == "1",
            "size": [p["window_width"], p["window_height"]], "panes": []})
        window["panes"].append({"cwd": p["pane_current_path"], "active": p["pane_active"] == "1", "command": commands.get(p["pane_id"], "")})
    return found


def session_key(own, session_id, created):
    """改了名还是它。tmux 重启后编号会从头来，所以带上创建时间。"""
    return f"{'own' if own else 'tmux'} {session_id} {created}"


class Memory:
    def __init__(self, file):
        self.file, self.boot = file, boot_id()
        self.sessions, self.gone = {}, {}
        self.closed = set()  # 你关掉的，但手上的清单可能是关之前列的，里面还有它
        self.written, self.at = None, 0

    def load(self):
        """上一次开机时开着的那些；这次开机记的就不用管，返回 {}。"""
        try:
            saved = json.loads(self.file.read_bytes())
            boot, sessions = saved["boot"], dict(saved["sessions"])
        except (OSError, ValueError, KeyError, TypeError):
            return {}
        if boot != self.boot:
            return sessions
        self.sessions = sessions
        return {}

    def update(self, now, alive):
        self.closed.intersection_update(alive)
        alive = {key: entry for key, entry in alive.items() if key not in self.closed}
        self.sessions.update(alive)
        self.gone = {key: self.gone.get(key, now) for key in self.sessions if key not in alive}
        for key, since in self.gone.items():
            if now - since > GRACE:
                del self.sessions[key]
        if now - self.at >= EVERY:
            self.save(now)

    def forget(self, key):
        self.closed.add(key)
        if self.sessions.pop(key, None):
            self.save(time.time())

    def save(self, now):
        data = json.dumps({"boot": self.boot, "sessions": self.sessions}, ensure_ascii=False, separators=(",", ":"))
        if data == self.written:
            return
        tmp = self.file.with_suffix(".tmp")
        with open(tmp, "w", opener=lambda path, flags: os.open(path, flags, 0o600)) as file:  # 命令行里可能有不想给别人看的
            file.write(data)
            file.flush()
            os.fsync(file.fileno())  # 突然断电也要留得住
        tmp.replace(self.file)
        self.written, self.at = data, now


def folder(path):
    return path if os.path.isdir(path) else str(Path.home())


def close_recording(directory):
    """在旧录像的结尾记一笔「重启过」。断电时最后一个记号可能只写了一半，先剪掉。"""
    segments = sorted(directory.glob("[0-9]*")) if directory.is_dir() else []
    if not segments:
        return
    last = segments[-1]
    stopped = last.stat().st_mtime
    with open(last, "r+b") as file:
        size = file.seek(0, os.SEEK_END)
        start = file.seek(max(0, size - 65536))
        tail = file.read()
        at = tail.rfind(MARK)
        if at >= 0 and b"\x07" not in tail[at:]:
            file.truncate(start + at)
        file.seek(0, os.SEEK_END)
        file.write(b"\x18\x1b[?1049l\x1b[0m" + MARK + b"R;%.3f\x07" % stopped)


def again(command, crowded):
    """重启前在跑的命令 → 打在提示符后面的。Claude Code 接着原来的对话；同一个文件夹里有几个，就让你挑。"""
    if re.fullmatch(r"\S*claude\S*( .*)?", command) and not re.search(r" (-c|-r|--continue|--resume)\b", command):
        return f"{command} {'--resume' if crowded else '--continue'}"
    return command


async def rebuild(tmux, entry, literal, argument):
    """在用户自己的 tmux 里照原样开一个会话，返回 [(窗格, 要打上去的命令)]；已经有同名的就 None。"""
    typed, active = [], None
    claudes = [p["cwd"] for w in entry["windows"].values() for p in w["panes"] if again(p["command"], False) != p["command"]]
    for window in entry["windows"].values():
        first, *others = window["panes"]
        name = ("-n", literal(window["name"])) if window["name"] else ()
        ids = ("-P", "-F", "#{session_id} #{window_id} #{pane_id}")
        if not typed:
            try:
                made = await tmux.run("new-session", "-d", *ids, "-s", literal(entry["name"]), *name, "-c", folder(first["cwd"]), "-x", window["size"][0], "-y", window["size"][1])
            except Exception as e:
                if "duplicate session" in str(e):
                    return None
                raise
        else:
            made = await tmux.run("new-window", "-d", *ids, "-t", f"{session}:", *name, "-c", folder(first["cwd"]))
        session, wid, pane = made.split()
        panes = [pane]
        for other in others:
            panes.append((await tmux.run("split-window", "-d", "-P", "-F", "#{pane_id}", "-t", panes[-1], "-c", folder(other["cwd"]),
                                         ";", "select-layout", "-t", wid, "tiled")).strip())  # 先摊匀，不然越切越小会切不下
        if others:
            await tmux.run("select-layout", "-t", wid, argument(window["layout"]))
        for pane, was in zip(panes, window["panes"]):
            if was["active"]:
                await tmux.run("select-pane", "-t", pane)
            typed.append((pane, again(was["command"], claudes.count(was["cwd"]) > 1)))
        if window["active"]:
            active = wid
    if active:
        await tmux.run("select-window", "-t", active)
    return typed


async def type_ahead(tmux, pane, command, argument):
    """等提示符出来、画面不动了，再把命令打上去。你已经在里面敲字了就算了。"""
    before = None
    for _ in range(60):
        await asyncio.sleep(1)
        now = await tmux.run("capture-pane", "-p", "-t", pane, ";", "display-message", "-p", "-t", pane, "#{cursor_x} #{cursor_y} #{pane_current_command}")
        column, _, running = now.rstrip("\n").rsplit("\n", 1)[-1].split(" ", 2)
        if running not in ("bash", "zsh", "fish", "sh"):
            return
        if now == before and column != "0":
            return await tmux.run("send-keys", "-t", pane, "-l", "--", argument(command))
        before = now
