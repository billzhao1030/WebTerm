"""起一个真的 server.py 和一个私有 tmux socket 来测，不碰默认 socket 上的会话。

    python3 tests/test_server.py
"""

import asyncio
import hashlib
import io
import getpass
import json
import os
import re
import shlex
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock
from urllib.parse import quote, unquote

import aiohttp

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SSO_DIR = tempfile.TemporaryDirectory()
os.environ["PORTBOARD_SSO"] = SSO_DIR.name + "/sso.json"  # 用自己的密码文件，不碰真的
TEST_HOME = tempfile.TemporaryDirectory()
os.environ["HOME"] = TEST_HOME.name  # 起的每个 shell 都会写 ~/.bash_history，别碰真的
Path(TEST_HOME.name, ".bashrc").write_text("PS1='\\$ '\n")  # 提示符里没有主机名：它可能碰巧带着要找的字
import notes  # noqa: E402
import server  # noqa: E402
from server import sso  # noqa: E402

TMUX_SOCKET = f"webterm-test-{os.getpid()}"
OUTSIDE_SOCKET = TMUX_SOCKET + "-out"
MAC = sys.platform == "darwin"  # 那边的文件名必须是 UTF-8，也没有 /proc


def tmux(*args, sock=TMUX_SOCKET):
    return subprocess.run(["tmux", "-L", sock, *args], capture_output=True, text=True)


def start_server(state_dir, prelude="pass", args=()):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    code = f"import os, sys; sys.path.insert(0, {str(ROOT)!r}); {prelude}; import server; server.main()"
    proc = subprocess.Popen(
        [sys.executable, "-c", code, "--port", str(port), "--tmux-socket", TMUX_SOCKET, "--outside-socket", OUTSIDE_SOCKET, "--state-dir", state_dir, *args],
        stdout=subprocess.DEVNULL, env={**os.environ, "XDG_DATA_HOME": f"{state_dir}/data"},  # 回收站也用临时的
    )
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port)).close()
            return proc, port
        except ConnectionRefusedError:
            time.sleep(0.05)
    raise RuntimeError("server 没起来")


async def eventually(check, seconds=5):
    deadline = time.monotonic() + seconds
    while True:
        value = await check()
        if value or time.monotonic() > deadline:
            return value
        await asyncio.sleep(0.05)


class Terminal:
    """最小的页面替身：收输出、按需确认。"""

    def __init__(self, ws, ack):
        self.ws, self.ack, self.output = ws, ack, bytearray()
        self.received = 0
        self.task = asyncio.create_task(self._read())

    async def _read(self):
        async for msg in self.ws:
            self.output += msg.data
            self.received += len(msg.data)
            if self.ack:
                await self.ws.send_json({"type": "ack", "bytes": len(msg.data)})

    async def type(self, text):
        await self.ws.send_bytes(text.encode())

    async def expect(self, marker, seconds=5):
        async def seen():
            return marker.encode() in self.output

        if not await eventually(seen, seconds):
            raise AssertionError(f"{seconds} 秒内没等到 {marker!r}，最后的输出：{bytes(self.output[-300:])!r}")

    async def close_code(self):
        await asyncio.wait_for(self.task, 5)
        return self.ws.close_code


class MemoryTest(unittest.TestCase):
    def test_closed_terminal_stays_closed(self):
        """关掉的那一刻正好在清点，旧清单里还有它，也不能再记回去。"""
        with tempfile.TemporaryDirectory() as folder:
            memory = server.revive.Memory(Path(folder) / "terminals.json")
            listed = {"own $1 1": {"name": "甲"}, "own $2 1": {"name": "乙"}}
            memory.update(100, listed)
            memory.forget("own $2 1")
            memory.update(102, listed)
            self.assertEqual(list(memory.sessions), ["own $1 1"])


class RestartTest(unittest.IsolatedAsyncioTestCase):
    """假装电脑重启：两份 tmux 都没了，记着的是上一次开机。"""

    async def asyncSetUp(self):
        self.own, self.outside = TMUX_SOCKET + "-boot", OUTSIDE_SOCKET + "-boot"
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = Path(folder.name)
        self.places = [self.state / "项目 一", self.state / "b"]
        for place in self.places:
            place.mkdir()
        self.addCleanup(self.kill_tmux)
        # 像真的服务那样由 systemd 起。替身和新版 systemd-run 一样，带 $ 的参数过不去
        stub = self.state / "bin/systemd-run"
        stub.parent.mkdir()
        stub.write_text(f"""#!/bin/bash
case "$*" in *'$'*) exit 9;; esac
echo x >> {shlex.quote(str(self.state / "apart"))}
while [ "$1" != -- ]; do shift; done; shift; exec "$@"
""")
        stub.chmod(0o755)
        env = mock.patch.dict(os.environ, {"INVOCATION_ID": "x", "PATH": f"{stub.parent}:{os.environ['PATH']}"})
        env.start()
        self.addCleanup(env.stop)
        self.start()

    def kill_tmux(self):
        for sock in (self.own, self.outside):
            tmux("kill-server", sock=sock)
            (Path(os.environ.get("TMUX_TMPDIR", "/tmp")) / f"tmux-{os.getuid()}" / sock).unlink(missing_ok=True)

    def start(self):
        self.proc, self.port = start_server(str(self.state), "import server, revive; server.LONG = 1; server.WATCH_EVERY = 0.2; revive.EVERY = 0",
                                            ("--tmux-socket", self.own, "--outside-socket", self.outside))
        self.addCleanup(self.stop, self.proc)

    def stop(self, proc):
        proc.terminate()
        proc.wait(10)

    async def call(self, method, path, **body):
        async with aiohttp.ClientSession(f"http://127.0.0.1:{self.port}", headers={"Origin": f"http://127.0.0.1:{self.port}"}) as http:
            async with http.request(method, path, json=body or None) as r:
                self.assertLess(r.status, 300, await r.text())
                return await r.json() if r.content_type == "application/json" else None

    def saved(self):
        return json.loads((self.state / "terminals.json").read_text())

    def out(self, *args):
        return tmux(*args, sock=self.outside).stdout

    async def test_restart(self):
        one, two = map(str, self.places)
        for name in ("甲", "乙", "关掉的"):
            await self.call("POST", "/api/sessions", name=name, cwd=one)
        await self.call("DELETE", "/api/sessions/" + quote("关掉的"))
        for key in ("echo 以前的输出", "sleep 4321"):
            tmux("send-keys", "-t", "=甲:", key, "Enter", sock=self.own)
            await asyncio.sleep(0.5)
        self.out("new-session", "-d", "-s", "工作 区", "-n", "看 #1", "-c", one, "-x", "150", "-y", "40")
        self.out("split-window", "-h", "-t", "工作 区:", "-c", two)
        self.out("resize-pane", "-t", "工作 区:.0", "-x", "100")
        self.out("new-window", "-d", "-t", "工作 区:", "-c", two)
        self.out("send-keys", "-t", "工作 区:0.1", " exec -a claude sleep 4321", "Enter")
        await self.call("PUT", "/api/order", names=["乙", "甲"])
        shape = "#{window_index} #{window_panes} #{window_width}x#{window_height} #{window_active} #{pane_width} #{pane_current_path}"
        before = self.out("list-panes", "-s", "-t", "=工作 区", "-F", shape)
        self.assertEqual(before.count("\n"), 3, before)

        async def remembered():
            commands = {p["command"].split()[0] for s in self.saved()["sessions"].values() for w in s["windows"].values() for p in w["panes"] if p["command"]}
            return commands == {"sleep", "claude"} and len(self.saved()["sessions"]) == 3
        self.assertTrue(await eventually(remembered), self.saved())
        self.assertEqual((self.state / "terminals.json").stat().st_mode & 0o777, 0o600)

        # 关机：tmux 先走。这时候不能把它们忘了
        self.kill_tmux()
        await asyncio.sleep(0.6)
        self.stop(self.proc)
        self.assertEqual(len(self.saved()["sessions"]), 3)

        # 同一次开机里 tmux 没了，是你自己关的，不替你开回来
        self.start()
        self.assertEqual(await self.call("GET", "/api/sessions"), [])
        self.stop(self.proc)

        saved = self.saved()
        log = next(s["log"] for s in saved["sessions"].values() if s["name"] == "甲")
        with open(sorted((self.state / "log" / log).iterdir())[-1], "ab") as file:
            file.write(b"\x1b]7337;C;12")  # 断电时只写了一半
        self.places[0].rename(self.state / "搬走了")
        (self.state / "terminals.json").write_text(json.dumps({**saved, "boot": "上一次"}))
        self.start()
        sessions = {s["name"]: s for s in await self.call("GET", "/api/sessions")}
        self.assertEqual(list(sessions), ["乙", "甲", "tmux:工作 区"])  # 排过的先后也还在
        self.assertEqual((self.state / "apart").read_text(), "x\n" * 2)  # 两份 tmux 各单独起一次
        self.assertEqual({tmux("show-options", "-sv", "exit-empty", sock=s).stdout.strip() for s in (self.own, self.outside)}, {"on"})

        async def was():  # 看守要先看过一眼
            return [s["was"] for s in await self.call("GET", "/api/sessions")] == [[], ["sleep"], ["claude"]]
        self.assertTrue(await eventually(was, 15), await self.call("GET", "/api/sessions"))
        self.assertEqual(sessions["甲"]["last"], "sleep 4321")

        async def same_shape():
            now = self.out("list-panes", "-s", "-t", "=工作 区", "-F", shape)
            return now == before.replace(one, os.path.expanduser("~"))  # 文件夹不在了就开在主目录
        self.assertTrue(await eventually(same_shape), (before, self.out("list-panes", "-s", "-t", "=工作 区", "-F", shape)))
        self.assertEqual(self.out("list-windows", "-t", "=工作 区", "-F", "#{window_name}").splitlines()[0], "看 #1")

        # 命令打在提示符后面，没有替你按回车
        async def typed():
            return re.search(r"\S.*claude 4321 --continue$", self.out("capture-pane", "-p", "-J", "-t", "工作 区:0.1").strip())
        self.assertTrue(await eventually(typed, 15), self.out("capture-pane", "-p", "-t", "工作 区:0.1"))
        recording = b"".join(p.read_bytes() for p in sorted((self.state / "log" / log).iterdir()))
        self.assertIn("以前的输出".encode(), recording)
        self.assertEqual((recording.count(b"\x1b]7337;R;"), recording.count(b"\x1b]7337;C;12\x18")), (1, 0))

        async def prompt_after():
            data = b"".join(p.read_bytes() for p in sorted((self.state / "log" / log).iterdir()))
            return b"\x1b]7337;P;" in data.split(b"\x1b]7337;R;")[1]
        self.assertTrue(await eventually(prompt_after), "新的 shell 接着录在后面")
        # 再重启一次：还没接着跑的命令，仍然记着
        self.assertEqual(self.saved()["boot"], server.revive.boot_id())
        self.assertIn("claude 4321", json.dumps(self.saved()))


class ServerTest(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.state = Path(cls.tmp.name)
        cls.proc, cls.port = start_server(cls.tmp.name)
        cls.host = f"127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(10)
        for sock in (TMUX_SOCKET, OUTSIDE_SOCKET):
            tmux("kill-server", sock=sock)
            # tmux 退出后会留下 socket 文件
            (Path(os.environ.get("TMUX_TMPDIR", "/tmp")) / f"tmux-{os.getuid()}" / sock).unlink(missing_ok=True)
        cls.tmp.cleanup()

    async def asyncSetUp(self):
        self.http = aiohttp.ClientSession(f"http://{self.host}", headers={"Origin": f"http://{self.host}", "Accept-Language": "zh-CN"})
        self.addAsyncCleanup(self.http.close)

    async def create(self, **body):
        async with self.http.post("/api/sessions", json=body) as r:
            self.assertEqual(r.status, 201, await r.text())
            return (await r.json())["name"]

    async def look(self, api, **body):
        async with self.http.post(api, json=body) as r:
            return r.status, await (r.json() if r.status == 200 else r.text())

    async def test_dirs(self):
        with tempfile.TemporaryDirectory() as top:
            root = Path(top)
            (root / "sub/inner").mkdir(parents=True)
            (root / "sub/.hidden").touch()
            (root / "b.txt").write_text("12345")
            (root / "断链").symlink_to("nowhere")
            (root / "locked").mkdir(mode=0)
            odd = os.fsencode(root) + b"/\xff\x1b"
            os.mkdir(odd if not MAC else os.fsencode(root) + "/é\x1b".encode())
            missing = f"{top}/nope"
            status, dirs = await self.look("/api/dirs", paths=[top, f"{top}/locked", missing, f"{top}/b.txt"])
            self.assertEqual(status, 200)
            items = {item["name"]: item for item in dirs[top]["items"]}
            self.assertEqual([item["dir"] for item in dirs[top]["items"]], [True] * 3 + [False] * 2, "文件夹在前")
            self.assertTrue(all(abs(i.pop("mtime") - time.time()) < 60 for i in items.values() if i["mtime"]), "改动时间")
            self.assertEqual(items["sub"], {"name": "sub", "dir": True, "link": False, "items": [1, 1]})
            self.assertEqual(items["b.txt"]["size"], 5)
            self.assertEqual((items["断链"]["size"], items["断链"]["link"]), (None, True))
            self.assertIsNone(items["locked"]["items"])
            self.assertEqual([dirs[p]["error"] for p in (f"{top}/locked", missing, f"{top}/b.txt")], ["没有权限", "已经不在了", "已经不在了"])
            name = next(n for n in items if n.endswith("\x1b"))  # 不是合法 UTF-8 的名字，拿去再问要还能找到
            _, dirs = await self.look("/api/dirs", paths=[f"{top}/{name}"])
            self.assertEqual(list(dirs.values()), [{"items": [], "more": 0}])
            (root / "many").mkdir()
            for i in range(server.LIST_MAX + 3):
                (root / f"many/{i}").touch()
            _, dirs = await self.look("/api/dirs", paths=[f"{top}/many"])
            self.assertEqual((len(dirs[f"{top}/many"]["items"]), dirs[f"{top}/many"]["more"]), (server.LIST_MAX, 3))
        for bad in ({}, {"paths": "x"}, {"paths": ["relative"]}, {"paths": [1]}, {"paths": ["/"] * (server.DIRS_MAX + 1)}):
            self.assertEqual((await self.look("/api/dirs", **bad))[0], 400, bad)

    async def test_notes(self):
        async def put(key, status=200, **change):
            async with self.http.put(f"/api/notes/{key}", json={"text": "一", "folder": "", "pinned": False, "deleted": False, "rev": 0, **change}) as r:
                self.assertEqual(r.status, status, await r.text())
                return await r.json() if status == 200 else await r.text()

        async def get(mark=""):
            async with self.http.get("/api/notes", params={"mark": mark}) as r:
                return await r.json()

        key, folder = "0123456789abcdef", self.state / "notes"
        first = await put(key, folder="  工作 \n 上  ")
        self.assertEqual((first["rev"], first["deleted"]), (1, None))
        got = await get()
        self.assertEqual([(n["id"], n["text"], n["folder"]) for n in got["notes"]], [(key, "一", "工作 上")])
        self.assertEqual(await get(got["mark"]), {"mark": got["mark"]}, "没变就不再给一遍")
        self.assertEqual((folder.stat().st_mode & 0o777, (folder / f"{key}.json").stat().st_mode & 0o777), (0o700, 0o600))
        self.assertEqual((await put(key, folder="工作 上"))["rev"], 1, "回话丢了，又存一次同样的")
        self.assertIn("别的设备", await put(key, 412, text="二"))
        self.assertIn("别的设备", await put(key, 412, pinned=True, folder="工作 上"))
        second = await put(key, text="二", rev=1)
        self.assertEqual((second["rev"], second["was"]), (2, got["mark"]))
        self.assertNotEqual(second["mark"], got["mark"])
        self.assertEqual((await put(key, text="二", rev=2, pinned=True))["updated"], second["updated"], "只是置顶，不算改过")
        async with self.http.delete(f"/api/notes/{key}") as r:
            self.assertEqual(r.status, 409, "没先删到最近删除里")
        self.assertTrue((await put(key, text="二", rev=3, deleted=True))["deleted"])
        for bad in ({"text": 1}, {"folder": None}, {"rev": "0"}, {"deleted": 1}, {"text": "x" * 600_000}, {"text": "\ud800"}):
            await put("f" * 16, 400, **bad)
        for name in ("..%2Fprefs", "x", "F" * 16):
            await put(name, 400)
        self.assertEqual(len((await get())["notes"]), 1)
        # 重新读一遍文件：都在，坏的那个跳过，过期的清掉
        (folder / "bad.json").write_text("{")
        with redirect_stderr(io.StringIO()):
            again = notes.Notes(folder)
            self.assertEqual([n["text"] for n in again.list()], ["二"])
        old = folder / f"{'a' * 16}.json"
        old.write_text(json.dumps({**again.notes[key], "deleted": time.time() - notes.KEEP - 5}))
        with redirect_stderr(io.StringIO()):
            self.assertEqual(len(notes.Notes(folder).list()), 1)
        self.assertFalse(old.exists())
        self.assertTrue((folder / "bad.json").exists(), "读不出来的不动它")
        async with self.http.delete(f"/api/notes/{key}") as r:
            self.assertEqual(r.status, 204)
        self.assertEqual((await get())["notes"], [])

    async def test_file(self):
        with tempfile.TemporaryDirectory() as top:
            root = Path(top)
            (root / "a.html").write_text("<script>中文</script>")
            (root / "gbk.txt").write_bytes("简体中文内容".encode("gbk"))
            (root / "bin").write_bytes(b"\x7fELF\0\0")
            (root / "x.PNG").write_bytes(b"\x89PNG\0")
            (root / "long").write_text("a" + "中" * server.TEXT_MAX)
            os.mkfifo(root / "pipe")
            async with asyncio.timeout(3):
                got = {name: await self.look("/api/file", path=f"{top}/{name}") for name in ("a.html", "gbk.txt", "bin", "x.PNG", "long", "pipe", "nope", "")}
            self.assertEqual((got["a.html"][1]["kind"], got["a.html"][1]["text"], got["a.html"][1]["cut"]), ("text", "<script>中文</script>", False))
            self.assertEqual(got["gbk.txt"][1]["text"], "简体中文内容")
            self.assertEqual(got["bin"][1]["kind"], "other")
            self.assertEqual((got["x.PNG"][1]["mime"], got["x.PNG"][1]["data"]), ("image/png", "iVBORwA="))
            self.assertTrue(got["long"][1]["cut"] and got["long"][1]["text"].endswith("中中"), "截断处不能是半个字")
            self.assertEqual(got["pipe"][1]["kind"], "other")
            self.assertEqual(got["nope"], (404, "已经不在了"))
            self.assertEqual(got[""][1]["kind"], "other", "文件夹不当文件读")
        async with self.http.post("/api/file", json={"path": "/etc/hostname"}, headers={"Origin": "http://evil.example"}) as r:
            self.assertEqual(r.status, 403)
        async with self.http.get("/api/file") as r:
            self.assertEqual(r.status, 405)

    async def sessions(self):
        async with self.http.get("/api/sessions") as r:
            self.assertEqual(r.status, 200)
            return {s["name"]: s for s in await r.json()}

    async def attach(self, name, ack=True, **query):
        ws = await self.http.ws_connect("/ws", params={"session": name, "cols": 100, "rows": 30, **query})
        return Terminal(ws, ack)

    async def shell(self, **kwargs):
        """新会话 + 已接上且 shell 就绪的终端。"""
        name = await self.create()
        term = await self.attach(name, **kwargs)
        await term.type("printf 'rea%s\\n' dy\r")
        await term.expect("ready")
        return name, term

    async def command_of(self, name):
        return (await self.sessions())[name]["command"]

    # ----- 终端 -----

    async def test_echo_keeps_utf8(self):
        _, term = await self.shell()
        await term.type("printf '你%s🙂\\n' 好\r")
        await term.expect("你好🙂")

    async def test_initial_size_and_resize_reach_the_shell(self):
        name, term = await self.shell()
        await term.type("stty size\r")
        await term.expect("30 100")
        await term.ws.send_json({"type": "resize", "cols": 132, "rows": 43})
        await asyncio.sleep(0.3)
        await term.type("stty size\r")
        await term.expect("43 132")

    async def test_malformed_control_messages_are_ignored(self):
        _, term = await self.shell()
        for text in ("不是 json", "[]", "null", '{"type":"resize"}', '{"type":"resize","cols":"a","rows":1}',
                     '{"type":"ack","bytes":-5}', '{"type":"resize","cols":999999999,"rows":-3}',
                     '{"type":"resize","cols":100,"rows":30}'):
            await term.ws.send_str(text)
        await term.type("printf 'ali%s\\n' ve\r")
        await term.expect("alive")

    async def test_one_megabyte_input_arrives_intact(self):
        _, term = await self.shell()
        line = "webterm 粘贴测试 0123456789 abcdefghijklmnopqrstuvwxyz|"
        data = (line * (1024 * 1024 // len(line.encode()) + 1)).encode()
        await term.type(f"stty raw -echo; printf 'g%s' o; head -c {len(data)} | sha256sum; stty sane\r")
        await term.expect("go")
        await term.ws.send_bytes(data)
        async with self.http.get("/api/sessions") as r:  # 大粘贴期间别的请求照样有响应
            self.assertEqual(r.status, 200)
        await term.expect(hashlib.sha256(data).hexdigest(), 50)

    async def test_ctrl_c_works_while_output_floods(self):
        name, term = await self.shell(ack=False)
        await term.type("yes 0123456789012345678901234567890123456789\r")

        async def stalled():
            before = term.received
            await asyncio.sleep(0.3)
            return term.received == before and before > server.PAUSE

        self.assertTrue(await eventually(stalled, 10), f"没确认也一直在发：{term.received}")
        self.assertLess(term.received, server.PAUSE + 128 * 1024)

        await term.type("\x03")

        async def back_to_shell():
            return await self.command_of(name) != "yes"

        self.assertTrue(await eventually(back_to_shell, 2))

        term.ack = True
        await term.ws.send_json({"type": "ack", "bytes": term.received})
        await term.type("yes\r")
        await asyncio.sleep(0.5)
        await term.type("\x03")
        await term.type("printf 'sto%s\\n' pped\r")
        await term.expect("stopped", 2)

    # ----- 断开 -----

    async def test_close_code_when_session_ends(self):
        _, term = await self.shell()
        await term.type("exit\r")
        self.assertEqual(await term.close_code(), 4001)

    async def test_close_code_when_only_detached(self):
        name, term = await self.shell()
        tmux("detach-client", "-s", f"={name}")
        self.assertEqual(await term.close_code(), 4002)
        self.assertIn(name, await self.sessions())

    async def test_close_code_when_session_is_missing(self):
        term = await self.attach("nope")
        self.assertEqual(await term.close_code(), 4004)

    async def test_disconnect_keeps_session_and_leaves_no_client(self):
        name, term = await self.shell()
        others = tmux("list-clients", "-t", f"={name}").stdout
        self.assertEqual(len(others.splitlines()), 1)
        term.ws._response.connection.transport.abort()  # 像断网一样，不走关闭握手

        async def client_gone():
            return not tmux("list-clients", "-t", f"={name}").stdout

        self.assertTrue(await eventually(client_gone))

        async def no_children():  # 僵尸也算在内
            rows = subprocess.run(["ps", "-axo", "ppid=,comm="], capture_output=True, text=True).stdout.splitlines()
            return not [row for row in rows if row.split()[0] == str(self.proc.pid)]

        self.assertTrue(await eventually(no_children))
        self.assertIn(name, await self.sessions())

    # ----- 会话 -----

    async def test_create_names(self):
        self.assertEqual(await self.create(name="work_1"), "work_1")
        async with self.http.post("/api/sessions", json={"name": "work_1"}) as r:
            self.assertEqual(r.status, 409)
        for bad in ("", " a", "a:b", "=a", "x" * 61, 5):
            async with self.http.post("/api/sessions", json={"name": bad}) as r:
                self.assertEqual(r.status, 400, bad)
        first, second = await self.create(), await self.create()
        self.assertRegex(first, r"^t\d+$")
        self.assertNotEqual(first, second)

    async def test_odd_existing_names(self):
        for wanted in ("my proj/x 50% 中.文", "$1", "wor"):
            tmux("new-session", "-d", "-s", wanted, sock=OUTSIDE_SOCKET)
            kept = wanted in tmux("list-sessions", "-F", "#{session_name}", sock=OUTSIDE_SOCKET).stdout.splitlines()
            name = wanted if kept else wanted.replace(".", "_")  # tmux 3.8 以前自己会换掉点
            tmux("new-session", "-d", "-s", name + "k", sock=OUTSIDE_SOCKET)  # 前缀相同的另一个会话不能被误伤
            plain, name = name, server.OUTSIDE + name
            self.assertIn(name, await self.sessions())
            term = await self.attach(name)
            await term.type("tmux display -p 'in=#{session_name}='\r")
            await term.expect(f"in={plain}=")
            url = f"http://{self.host}/api/sessions/" + "".join(f"%{b:02X}" for b in name.encode())
            for _ in range(2):  # 再删一次也是 204
                async with aiohttp.request("DELETE", aiohttp.client.URL(url, encoded=True),
                                           headers={"Origin": f"http://{self.host}"}) as r:
                    self.assertEqual(r.status, 204)
            self.assertEqual(await term.close_code(), 4001)
            names = await self.sessions()
            self.assertNotIn(name, names)
            self.assertIn(name + "k", names)

    async def test_windows(self):
        out = lambda *args: tmux(*args, sock=OUTSIDE_SOCKET).stdout.strip()
        out("new-session", "-d", "-s", "win", "-c", TEST_HOME.name)
        now = lambda: out("list-windows", "-t", "win", "-F", "#{window_index}#{?window_active,*,}").split()
        async def ask(act, index=None, status=200, name="tmux:win"):
            async with self.http.post("/api/windows", json={"session": name, "do": act, "index": index}) as r:
                self.assertEqual(r.status, status, await r.text())
                return await r.json() if status == 200 else await r.text()
        async def at_home(): return os.path.realpath(out("display-message", "-p", "-t", "win", "#{pane_current_path}")) == os.path.realpath(TEST_HOME.name)

        self.assertTrue(await eventually(at_home))
        self.assertEqual(await ask("next"), {})  # 只有一个，没处可换
        self.assertEqual(await ask("go", 1), {})  # 下一个还没有的号：新建，在同一个文件夹
        self.assertEqual(now(), ["0", "1*"])
        self.assertTrue(await eventually(at_home))
        self.assertEqual(await ask("go", 5), {"free": 2})
        self.assertEqual(now(), ["0", "1*"])
        for act, index, want in (("go", 0, ["0*", "1"]), ("next", None, ["0", "1*"]), ("next", None, ["0*", "1"]), ("previous", None, ["0", "1*"]), ("add", None, ["0", "1", "2*"])):
            self.assertEqual(await ask(act, index), {})
            self.assertEqual(now(), want, act)
        await ask("go", 10, 400), await ask("go", None, 400), await ask("no", 1, 400), await ask("next", name="t1", status=400), await ask("next", name="tmux:nope", status=404)

    async def test_panes_add_close_even(self):
        out = lambda *args: tmux(*args, sock=OUTSIDE_SOCKET).stdout.strip()
        out("new-session", "-d", "-s", "row", "-x", "151", "-y", "41", "-c", TEST_HOME.name)
        sizes = lambda: [tuple(map(int, line.split())) for line in out("list-panes", "-t", "row", "-F", "#{pane_width} #{pane_height}").splitlines()]
        async def ask(act, status=200, name="tmux:row", **more):
            async with self.http.post("/api/panes", json={"session": name, "do": act, **more}) as r:
                self.assertEqual(r.status, status, await r.text())
                return await r.json() if status == 200 else await r.text()

        async def at_home(): return os.path.realpath(out("display-message", "-p", "-t", "row", "#{pane_current_path}")) == os.path.realpath(TEST_HOME.name)

        where = lambda: out("list-panes", "-t", "row", "-F", "#{pane_index}: start=#{pane_start_path} now=#{pane_current_path} #{pane_current_command}")
        first = where()
        self.assertTrue(await eventually(at_home), first)  # 第一格自己要先就位，加出来的跟着它
        # 加到四格，每次都分匀，新的那格在同一个文件夹
        for n, widths in ((2, [75, 75]), (3, [50, 50, 49]), (4, [37, 37, 37, 37])):
            self.assertEqual(await ask("add"), {})
            self.assertEqual([w for w, _ in sizes()], widths, n)
            # 刚建出来的一瞬间 bash 还没进到文件夹里，等它到了再加下一格
            self.assertTrue(await eventually(at_home), f"{n}\n一开始 {first}\n现在 {where()}")
        # 停在提示符上的，直接关，剩下的分匀
        await asyncio.sleep(0.3)
        self.assertEqual(await ask("close"), {})
        self.assertEqual([w for w, _ in sizes()], [50, 50, 49])

        # 上下拖成 30 / 10 以后，在上面那排加，只动那一排
        out("split-window", "-v", "-f", "-t", "row:")
        out("resize-pane", "-t", "row:.3", "-y", "10")
        out("select-pane", "-t", "row:.2")
        await ask("add")
        self.assertEqual(sizes(), [(37, 30), (37, 30), (37, 30), (37, 30), (151, 10)])
        # 全部等分，两个方向都分
        out("resize-pane", "-t", "row:.0", "-x", "80")
        await ask("even")
        self.assertEqual(sizes(), [(37, 20)] * 4 + [(151, 20)])
        before = out("display-message", "-p", "-t", "row", "#{window_layout}")
        await ask("even")
        self.assertEqual(out("display-message", "-p", "-t", "row", "#{window_layout}"), before)

        # 有程序在跑：先不动，告诉网页要问什么；问过了才关，关的是问的那一格
        out("select-pane", "-t", "row:.4")
        out("respawn-pane", "-k", "-t", "row:.4", "sleep 1234")
        pane = out("display-message", "-p", "-t", "row", "#{pane_id}")
        await asyncio.sleep(0.5)
        self.assertEqual(await ask("close"), {"pane": pane, "running": "sleep", "last": None})
        self.assertEqual(len(sizes()), 5)
        out("select-pane", "-t", "row:.0")
        self.assertEqual(await ask("close", pane=pane), {})
        self.assertNotIn(pane, out("list-panes", "-t", "row", "-F", "#{pane_id}").split())
        self.assertEqual(sizes(), [(37, 41)] * 4)
        self.assertEqual(await ask("close", pane=pane), {}, "已经没了就当关好了")

        # 最后一格：窗口、会话会跟着没，也要先问
        out("new-window", "-t", "row:")
        await asyncio.sleep(0.3)
        self.assertEqual((await ask("close"))["last"], "window")
        out("new-session", "-d", "-s", "single")
        await asyncio.sleep(0.3)
        self.assertEqual((await ask("close", name="tmux:single"))["last"], "session")
        self.assertIn("single", out("list-sessions", "-F", "#{session_name}").split())
        # 别的会话里的窗格关不到
        other = out("display-message", "-p", "-t", "single", "#{pane_id}")
        await ask("close", pane=other)
        self.assertIn("single", out("list-sessions", "-F", "#{session_name}").split())

        out("new-session", "-d", "-s", "thin", "-x", "3", "-y", "10")
        await ask("add", name="tmux:thin")
        self.assertIn("太窄", await ask("add", 409, name="tmux:thin"))
        await ask("add", 404, name="tmux:nobody")
        for bad in ({"name": "row"}, {"act": "burn"}, {"pane": 3}):
            await ask(bad.pop("act", "add"), 400, **bad)

    async def test_same_name_inside_and_outside_do_not_mix(self):
        tmux("new-session", "-d", "-s", "twin", sock=OUTSIDE_SOCKET)
        await self.create(name="twin")
        await self.http.delete("/api/sessions/twin")
        names = await self.sessions()
        self.assertNotIn("twin", names)
        self.assertIn("tmux:twin", names)

    async def test_new_terminal_starts_in_given_directory(self):
        with tempfile.TemporaryDirectory(suffix=" 中文") as cwd:
            name = await self.create(cwd=cwd)

            async def there():
                return (await self.sessions())[name]["cwd"] == os.path.realpath(cwd)

            self.assertTrue(await eventually(there))
        for bad in ("relative", "/nope/nope", 5, None):
            await self.create(cwd=bad)

    async def rename(self, address, name):
        async with self.http.patch(f"/api/sessions/{quote(address, safe='')}", json={"name": name}) as r:
            return r.status, (await r.json())["name"] if r.status == 200 else await r.text()

    async def test_rename(self):
        """网页上改的就是 tmux 会话的真名。"""
        name = await self.create()
        for sock, address, prefix in ((TMUX_SOCKET, name, ""), (OUTSIDE_SOCKET, "tmux:named", "tmux:")):
            if prefix:
                tmux("new-session", "-d", "-s", "named", sock=sock)
                tmux("set-option", "-t", "named", "@webterm_title", "旧版起的名字", sock=sock)
                self.assertEqual((await self.sessions())[address]["title"], "旧版起的名字")
            key = {k: (await self.sessions())[address][k] for k in ("id", "created")}
            for typed, wanted in (("训练 日志", "训练 日志"), ("v1.2: 新", "v1_2_ 新"), ("#{pid} #(touch ~/pwned) 50%H", "#{pid} #(touch ~/pwned) 50%H"), ("-t x", "t x"),
                                  ("=9", "9"), ("a$HOME\\b", "a_HOME_b"), ("a;", "a;"), ("a/b 'c' \"d\" *", "a/b 'c' \"d\" *"), ("带\t制表\n换行", "带制表换行"), ("x" * 99, "x" * server.NAME_MAX)):
                status, address = await self.rename(address, typed)
                self.assertEqual((status, address), (200, prefix + wanted))
                self.assertIn(wanted, tmux("list-sessions", "-F", "#{session_name}", sock=sock).stdout.splitlines())
                session = (await self.sessions())[address]
                self.assertEqual({k: session[k] for k in key} | {"title": session["title"]}, key | {"title": ""})
            tmux("new-session", "-d", "-s", "占了", sock=sock)
            self.assertEqual((await self.rename(address, "占了"))[0], 409)
            self.assertEqual((await self.rename(address, "=.:"))[1], prefix + "__" if prefix else "__")
            address = prefix + "__"
            self.assertEqual((await self.rename(address, "@-="))[0], 400)
            if prefix:
                self.assertEqual((await self.rename(address, " "))[0], 400)
            else:
                self.assertRegex((await self.rename(address, " "))[1], r"^t\d+$")
        self.assertFalse((Path(TEST_HOME.name) / "pwned").exists())
        for body in (b"{}", b"[]", b"x", b'{"name": 5}'):
            async with self.http.patch(f"/api/sessions/{name}", data=body) as r:
                self.assertEqual(r.status, 400)
        self.assertEqual((await self.rename("nope", "x"))[0], 404)

    async def test_renamed_session_can_be_attached_and_killed(self):
        address = (await self.rename(await self.create(), "训练 #1/甲"))[1]
        term = await self.attach(address)
        await term.type("echo in-$((1+1))\r")
        await term.expect("in-2")
        address = (await self.rename(address, "改了 接着用"))[1]
        await term.type("echo still-$((1+1))\r")
        await term.expect("still-2")
        async with self.http.delete(f"/api/sessions/{quote(address, safe='')}") as r:
            self.assertEqual(r.status, 204)
        self.assertNotIn(address, await self.sessions())
        self.assertEqual(await self.create(name="重开 #(x)"), "重开 #(x)")

    async def test_every_string_is_translated(self):
        static = Path(server.__file__).parent / "static"
        used, bare = set(), []
        for name in sorted(p.stem for p in static.glob("*.js") if p.stem != "i18n"):
            for number, line in enumerate((static / f"{name}.js").read_text().splitlines(), 1):
                code = re.sub(r"(^|\s)(//|/\*)\s.*", "", line)
                used |= {re.sub(r"\$\{[^}]*\}", "{}", text) for text in re.findall(r"\bt`([^`]*)`", code)}
                left = re.sub(r"\bt`[^`]*`|'(简体中文|语言 / Language|中|W0中|mmiiWl0中)'|/\S*[，。]\S*/", "", code)
                bare += [f"{name}.js:{number} {left.strip()}"] if re.search(r"[\u4e00-\u9fff]", left) else []
        self.assertEqual(bare, [], "这几句没有用 t`…`")
        table = (static / "i18n.js").read_text().split("const EN = {")[1].split("\n};")[0]
        table = re.sub(r"(?m)^\s*//.*", "", table)
        translated = set(re.findall(r"'([^']*)':\s", table))
        self.assertEqual((used - translated, translated - used), (set(), set()), "（没翻的，多余的）")

    async def test_errors_follow_the_language(self):
        with tempfile.TemporaryDirectory() as tmp:
            locked = Path(tmp) / "locked"
            locked.mkdir(mode=0)  # 别指望 /root：有的 Mac 上 /var/root 谁都能看
            try:
                for language, wanted in (("zh-CN,zh;q=0.9", "没有权限"), ("en", "No permission"), ("", "No permission")):
                    async with self.http.post("/api/dirs", json={"paths": [str(locked)]}, headers={"Accept-Language": language}) as r:
                        self.assertIn(wanted, json.dumps(await r.json(), ensure_ascii=False))
            finally:
                locked.chmod(0o700)

    async def upload(self, folder, name, data):
        async with self.http.post("/api/upload", params={"dir": str(folder), "name": name}, data=data) as r:
            return r.status, (await r.json())["path"] if r.status == 201 else await r.text()

    async def test_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            big = os.urandom(20_000_000)  # 比别的接口允许的请求体大
            self.assertEqual(await self.upload(tmp, "大 文件.bin", big), (201, str(tmp / "大 文件.bin")))
            self.assertEqual((tmp / "大 文件.bin").read_bytes(), big)
            self.assertEqual((await self.upload(tmp, "大 文件.bin", b"new"))[1], str(tmp / "大 文件 (1).bin"))  # 从不覆盖
            self.assertEqual((tmp / "大 文件.bin").read_bytes(), big)
            (tmp / "link").symlink_to(tmp / "elsewhere")
            self.assertEqual((await self.upload(tmp, "link", b"x"))[1], str(tmp / "link (1)"))
            self.assertFalse((tmp / "elsewhere").exists())
            self.assertEqual((await self.upload(tmp, "empty", b""))[0], 201)
            for folder, name in ((tmp, "../x"), (tmp, ".."), (tmp, ""), (tmp, "a/b"), ("relative", "x"), (tmp, "a\0b")):
                self.assertEqual((await self.upload(folder, name, b"x"))[0], 400, name)
            self.assertEqual(await self.upload("/proc", "x", b"x"), (409, await self.why_not("/proc")))
            self.assertEqual((await self.upload(tmp / "nope", "x", b"x"))[0], 409)
            before = sorted(tmp.iterdir())
            # 传到一半断了
            r, w = await asyncio.open_connection("127.0.0.1", self.port)
            w.write(f"POST /api/upload?dir={quote(str(tmp))}&name=half HTTP/1.1\r\nHost: {self.host}\r\nOrigin: http://{self.host}\r\nContent-Length: 1000\r\n\r\nabc".encode())
            await w.drain()
            self.assertTrue(await eventually(self.exists(tmp / "half")))
            w.close()
            self.assertTrue(await eventually(self.exists(tmp / "half", False)))
            self.assertEqual(sorted(tmp.iterdir()), before)
            async with aiohttp.ClientSession(f"http://{self.host}", headers={"Origin": "http://evil.example"}) as http:
                async with http.post("/api/upload", params={"dir": str(tmp), "name": "evil"}, data=b"x") as r:
                    self.assertEqual(r.status, 403)

    async def test_folders_and_trash(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            trash = self.state / "data/Trash"
            self.assertEqual(await self.look("/api/mkdir", dir=str(tmp), name="新 的"), (201, json.dumps({"path": str(tmp / "新 的")})))
            self.assertTrue((tmp / "新 的").is_dir())
            self.assertEqual(await self.look("/api/mkdir", dir=str(tmp), name="新 的"), (409, "已经有同名的了"))
            for folder, name in ((tmp, "a/b"), (tmp, ".."), (tmp, ""), ("relative", "x"), (tmp, "a\0b")):
                self.assertEqual((await self.look("/api/mkdir", dir=str(folder), name=name))[0], 400, name)
            self.assertEqual(await self.look("/api/mkdir", dir=str(tmp / "nope"), name="x"), (409, "已经不在了"))

            async def remove(path):
                status, answer = await self.look("/api/trash", path=str(path))
                self.assertEqual(status, 200, answer)
                self.assertFalse(os.path.lexists(path))
                return Path(answer["kept"])

            # 文件、同名的、有东西的文件夹、链接、名字不是 UTF-8 的，都能删，都能放回来
            (tmp / "新 的/里面.txt").write_text("1")
            (tmp / "a.txt").write_text("first")
            (tmp / "link").symlink_to(tmp / "新 的")
            odd = Path(os.fsdecode(os.fsencode(tmp) + (b"/e%41" if MAC else b"/\xff%41")))
            odd.write_text("odd")
            first = await remove(tmp / "a.txt")
            self.assertEqual(first, trash / "files/a.txt")
            self.assertRegex((trash / "info/a.txt.trashinfo").read_text(), rf"^\[Trash Info\]\nPath={re.escape(os.path.realpath(tmp))}/a\.txt\nDeletionDate=\d{{4}}-\d\d-\d\dT[\d:]{{8}}\n$")
            (tmp / "a.txt").write_text("second")
            second = await remove(tmp / "a.txt")
            self.assertNotEqual(first, second)
            link = await remove(tmp / "link")
            self.assertTrue((tmp / "新 的/里面.txt").exists())
            folder, strange = await remove(tmp / "新 的"), await remove(odd)
            for kept in (link, folder, strange, second):
                self.assertEqual((await self.look("/api/restore", kept=str(kept)))[0], 204)
            self.assertEqual(((tmp / "link/里面.txt").read_text(), odd.read_text(), (tmp / "a.txt").read_text()), ("1", "odd", "second"))
            # 原来的地方又有了同名的：不覆盖
            self.assertEqual(await self.look("/api/restore", kept=str(first)), (409, "已经有同名的了"))
            self.assertEqual((first.read_text(), (tmp / "a.txt").read_text()), ("first", "second"))
            self.assertEqual([p.name for p in (trash / "info").iterdir()], ["a.txt.trashinfo"])

            self.assertEqual(await self.look("/api/trash", path=str(first)), (409, "不行：它已经在回收站里了"))
            self.assertEqual((await self.look("/api/trash", path=str(self.state / "data")))[0], 409)  # 回收站自己在里面
            self.assertEqual((await self.look("/api/trash", path="/etc/hostname"))[0], 409)
            self.assertEqual(await self.look("/api/trash", path=str(tmp / "nope")), (409, "已经不在了"))
            for path in ("/", f"{tmp}/..", f"{tmp}/", "relative", f"{tmp}/a\0"):
                self.assertEqual((await self.look("/api/trash", path=path))[0], 400, path)
            for kept in (str(tmp / "a.txt"), str(trash / "files/nope")):
                self.assertIn((await self.look("/api/restore", kept=kept))[0], (400, 409), kept)
            self.assertEqual([p.name for p in (trash / "info").iterdir()], ["a.txt.trashinfo"])  # 没删成的不留痕迹

    @unittest.skipUnless(os.path.exists("/dev/shm") and os.stat("/dev/shm").st_dev != os.stat("/tmp").st_dev, "要有第二个盘")
    async def test_trash_on_another_disk(self):
        mine = Path(f"/dev/shm/.Trash-{os.getuid()}")
        before = set(mine.glob("*/*"))
        if not mine.exists():
            self.addCleanup(lambda: [folder.rmdir() for folder in (mine / "files", mine / "info", mine)])
        with tempfile.TemporaryDirectory(dir="/dev/shm") as tmp:
            file = Path(tmp, "别的盘.txt")
            file.write_text("x")
            status, answer = await self.look("/api/trash", path=str(file))
            self.assertEqual((status, Path(answer["kept"]).parent, file.exists()), (200, mine / "files", False))
            self.assertEqual((await self.look("/api/restore", kept=answer["kept"]))[0], 204)
            self.assertEqual(file.read_text(), "x")
        self.assertEqual(set(mine.glob("*/*")), before)

    async def fetch(self, path, **headers):
        async with self.http.post("/api/download", data={"path": json.dumps(str(path))}, headers=headers) as r:
            return r.status, r.headers, await r.read()

    async def test_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            big = os.urandom(3 << 20)
            (tmp / "大 的\"%.bin").write_bytes(big)
            status, headers, data = await self.fetch(tmp / "大 的\"%.bin")
            self.assertEqual((status, data == big, headers["Content-Length"]), (200, True, str(len(big))))
            self.assertEqual(headers["Content-Disposition"], "attachment; filename*=UTF-8''%E5%A4%A7%20%E7%9A%84%22%25.bin")
            self.assertEqual((headers["Content-Type"], headers["X-Content-Type-Options"]), ("application/octet-stream", "nosniff"))
            (tmp / "x.html").write_text("<script>1</script>")
            self.assertEqual((await self.fetch(tmp / "x.html"))[1]["Content-Type"], "application/octet-stream")
            odd = Path(os.fsdecode(os.fsencode(tmp) + (b"/e" if MAC else b"/\xff")))
            odd.write_bytes(b"")
            self.assertEqual((await self.fetch(odd))[::2], (200, b""))
            # 文件夹：打成一个包
            folder = tmp / "-文件夹"
            (folder / "里").mkdir(parents=True)
            (folder / "里/a").write_text("A")
            (tmp / "link").symlink_to(folder)
            for path, name in ((folder, "-文件夹"), (tmp / "link", "link")):
                status, headers, data = await self.fetch(path)
                self.assertEqual((status, unquote(headers["Content-Disposition"].split("''")[1])), (200, f"{name}.tar.gz"))
                with tarfile.open(fileobj=io.BytesIO(data)) as tar:
                    self.assertEqual(tar.extractfile("-文件夹/里/a").read(), b"A")
            # 里面有读不了的：断开，不给一份缺东西的
            (folder / "锁").write_text("x")
            (folder / "锁").chmod(0)
            with self.assertRaises(aiohttp.ClientError):
                await self.fetch(folder)
            self.assertEqual((await self.fetch(folder / "锁"))[0], 404)
            os.mkfifo(tmp / "pipe")
            for path, wanted in ((tmp / "pipe", 404), (tmp / "nope", 404), ("relative", 400), ("/", 400), (f"{tmp}/..", 400), (f"{tmp}/a\0", 400)):
                self.assertEqual((await self.fetch(path))[0], wanted, path)
            async with self.http.post("/api/download", data={"path": "不是 JSON"}) as r:
                self.assertEqual(r.status, 400)
            self.assertEqual((await self.fetch(tmp / "x.html", Origin="http://evil.example"))[0], 403)

    async def test_last_command(self):
        name = await self.create()

        async def last():
            async with self.http.get("/api/sessions") as r:
                return next(s["last"] for s in await r.json() if s["name"] == name)

        async def run(text, wanted):
            tmux("send-keys", "-t", f"={name}:", "-l", text)
            tmux("send-keys", "-t", f"={name}:", "Enter")

            async def same():
                return await last() == wanted
            self.assertTrue(await eventually(same), f"{text!r}：{await last()!r}")

        self.assertEqual(await last(), "")
        await run("HISTCONTROL=ignoreboth", "HISTCONTROL=ignoreboth")  # Ubuntu 的默认
        await run("echo 你好", "echo 你好")
        await run("seq 40000", "seq 40000")  # 输出很多，记号早就被推远了
        await asyncio.sleep(0.5)
        self.assertEqual(await last(), "seq 40000")
        await run(" echo secret", "seq 40000")  # 空格开头是不想留下的
        await asyncio.sleep(0.3)
        self.assertEqual(await last(), "seq 40000")
        await run("true", "true")

    async def test_shared_prefs_and_start_folder(self):
        async with self.http.put("/api/prefs", json={"theme": "night"}) as r:
            self.assertEqual(r.status, 204)
        async with self.http.get("/api/prefs") as r:
            self.assertEqual(await r.json(), {"theme": "night"})
        async with self.http.put("/api/prefs", data=b"[1]") as r:
            self.assertEqual(r.status, 400)
        home = os.path.expanduser("~")
        for cwd, wanted in (("~", home), ("~/没有这个", home), ("/usr/lib", "/usr/lib"), ("usr", home), ("/usr\0", home)):
            name = await self.create(cwd=cwd)

            async def there():  # 刚起来的一瞬间，新进程可能还没切到那个目录
                async with self.http.get("/api/sessions") as r:
                    return next(s["cwd"] for s in await r.json() if s["name"] == name) == os.path.realpath(wanted)
            self.assertTrue(await eventually(there), cwd)

    async def test_monitor(self):
        async def get(path, **params):
            async with self.http.get(path, params=params) as r:
                return r.status, await r.json() if r.status == 200 else await r.text()

        status, first = await get("/api/monitor")
        self.assertEqual(status, 200)
        self.assertEqual(len(first["cores"]), os.cpu_count())
        total = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        self.assertEqual(round(first["memory"]["total"]), round(total / 1024 / 1024))
        self.assertEqual(first["disks"][0]["path"], "/")
        busy = await asyncio.create_subprocess_exec(sys.executable, "-c", "while True: pass")
        try:
            await asyncio.sleep(3.2)  # 进程表每 3 秒才重算
            _, second = await get("/api/monitor", since=first["ts"])
            row = next(row for row in second["top"] if row["pid"] == busy.pid)
        finally:
            busy.kill()
            await busy.wait()
        self.assertGreater(row["cpu"], 30)
        self.assertEqual((row["user"], row["command"].partition(" ")[2]), (getpass.getuser(), "-c while True: pass"))
        self.assertTrue(second["history"] and all(point["ts"] > first["ts"] for point in second["history"]))  # 只给没见过的
        several = await asyncio.gather(*(get("/api/monitor") for _ in range(5)))
        self.assertEqual(len({one["ts"] for _, one in several}), 1)  # 几个人同时看，只采一次
        _, load = await get("/api/load")
        self.assertEqual(set(load), {"cpu", "mem", "gpu", "vram", "disk", "stopped"})
        self.assertTrue(0 <= load["cpu"] <= 100 and 0 < load["mem"] <= 100)
        self.assertEqual((await get("/api/monitor", since="x"))[0], 400)
        async with self.http.get("/api/monitor", headers={"Host": "evil.example"}) as r:
            self.assertEqual(r.status, 403)

    async def test_save_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)

            async def read(name):
                return (await self.look("/api/file", path=str(tmp / name)))[1]

            async def save(name, text, version):
                return await self.look("/api/save", path=str(tmp / name), text=text, version=version)

            # 编码、换行、BOM、权限、链接都照旧
            for name, before, after in (("a.sh", b"echo 1\n", "echo 2\n中文 🙂"), ("crlf.txt", b"a\r\nb\r\n", "a\nc\n"), ("gbk.txt", "简体中文".encode("gbk"), "改成繁體"),
                                        ("bom.csv", b"\xef\xbb\xbfa,b", "a,c"), ("empty", b"", "x\n")):
                (tmp / name).write_bytes(before)
                (tmp / name).chmod(0o750)
                (tmp / f"link-{name}").symlink_to(tmp / name)
                file = await read(f"link-{name}")
                self.assertTrue(file["version"], name)
                status, answer = await save(f"link-{name}", after, file["version"])
                self.assertEqual(status, 200, answer)
                encoding, eol = {"gbk.txt": ("gbk", "\n"), "bom.csv": ("utf-8-sig", "\n"), "crlf.txt": ("utf-8", "\r\n")}.get(name, ("utf-8", "\n"))
                self.assertEqual((tmp / name).read_bytes(), after.replace("\n", eol).encode(encoding))
                self.assertEqual(((tmp / name).stat().st_mode & 0o777, (tmp / f"link-{name}").is_symlink()), (0o750, True))
                self.assertEqual(answer["version"], (await read(name))["version"])
            # 硬链接的两头还是同一个文件
            os.link(tmp / "a.sh", tmp / "same.sh")
            self.assertEqual((await save("a.sh", "3", (await read("a.sh"))["version"]))[0], 200)
            self.assertEqual((tmp / "same.sh").read_text(), "3")
            # 贴在文件上的属性还在
            (tmp / "tagged").write_text("1")
            if MAC:
                subprocess.run(["xattr", "-w", "user.tag", "red", tmp / "tagged"], check=True)
            else:
                os.setxattr(tmp / "tagged", "user.tag", b"red")
            self.assertEqual((await save("tagged", "2", (await read("tagged"))["version"]))[0], 200)
            tag = subprocess.check_output(["xattr", "-p", "user.tag", tmp / "tagged"]).strip() if MAC else os.getxattr(tmp / "tagged", "user.tag")
            self.assertEqual((tag, (tmp / "tagged").read_text()), (b"red", "2"))
            # 别处改过：不盖掉
            old = (await read("crlf.txt"))["version"]
            (tmp / "crlf.txt").write_text("别人改的")
            self.assertEqual((await save("crlf.txt", "我改的", old))[0], 412)
            self.assertEqual((tmp / "crlf.txt").read_text(), "别人改的")
            # 改不了的：只读、二进制、太大、换行混着、不是正经文字
            for name, data in (("readonly", b"x"), ("bin", b"a\0b"), ("big", b"a" * (server.TEXT_MAX + 1)), ("mixed", b"a\r\nb\n"), ("broken", b"ok \xff\xff\xff\n")):
                (tmp / name).write_bytes(data)
                (tmp / name).chmod(0o440 if name == "readonly" else 0o640)
                self.assertFalse((await read(name)).get("version"), name)
                self.assertEqual((await save(name, "x", hashlib.sha256(data).hexdigest()))[0], 409, name)
                self.assertEqual((tmp / name).read_bytes(), data)
            self.assertEqual((await save("nope", "x", old))[0], 409)
            self.assertFalse((tmp / "nope").exists())
            version = (await read("a.sh"))["version"]
            self.assertEqual((await save("a.sh", "a" * (server.TEXT_MAX + 1), version))[0], 409)
            for bad in ({"path": "a.sh"}, {"text": 1}, {"version": None}, {"text": "\ud800"}):
                body = {"path": str(tmp / "a.sh"), "text": "x", "version": version, **bad}
                self.assertEqual((await self.look("/api/save", **body))[0], 400, bad)
            self.assertEqual([p.name for p in tmp.iterdir() if p.name.startswith(".")], [])
            async with self.http.post("/api/save", json={"path": str(tmp / "a.sh"), "text": "evil", "version": version}, headers={"Origin": "http://evil.example"}) as r:
                self.assertEqual(r.status, 403)
            self.assertEqual((tmp / "a.sh").read_text(), "3")

    def test_gpu_goes_idle(self):
        def run(*spells, memory=90):
            """spells：(多久, 使用率)；每分钟采一次。返回说了几次、最后一次说的。"""
            work, said, now = server.sysmon.Work(), [], 1000
            for minutes, util, *held in spells:
                for _ in range(minutes):
                    now += 60
                    work.look(now, util, held[0] if held else memory)
                    if work.stopped and work.stopped not in said:
                        said.append(work.stopped)
            return said
        self.assertEqual(run((30, 95), (2, 0)), [])  # 刚停一会儿，可能在存档
        self.assertEqual(run((30, 95), (2, 0), (30, 95), (2, 0)), [])
        said = run((30, 95), (10, 0))
        self.assertEqual([(s["seconds"], s["held"]) for s in said], [(1800, True)])  # 显存还占着，可能卡住了
        self.assertEqual([s["held"] for s in run((30, 95), (10, 0, 1))], [False])  # 程序退了
        self.assertEqual(run((5, 95), (30, 0)), [])  # 只跑了一小会儿，不用说
        self.assertEqual(len(run((30, 95), (10, 0), (30, 95), (10, 0))), 2)
        self.assertEqual(run((600, 0)), [])

    async def test_order(self):
        """自己排的先后：所有设备一样，改名不变，新开的在最后，记坏了也能用。"""
        a, b, c = [await self.create() for _ in range(3)]
        tmux("new-session", "-d", "-s", "order-x", sock=OUTSIDE_SOCKET)
        tmux("new-session", "-d", "-s", "order-y", sock=OUTSIDE_SOCKET)
        x, y = "tmux:order-x", "tmux:order-y"

        async def names(*wanted):
            async with self.http.get("/api/sessions") as r:
                return [s["name"] for s in await r.json() if s["name"] in wanted]

        async def arrange(value):
            async with self.http.put("/api/order", json={"names": value}) as r:
                return r.status

        self.assertEqual(await names(a, b, c, x, y), [a, b, c, x, y])
        self.assertEqual(await arrange([y, c, "不存在", a, b, x]), 204)
        self.assertEqual(await names(a, b, c, x, y), [c, a, b, y, x])  # 自己的总在前
        async with self.http.patch(f"/api/sessions/{c}", json={"name": "改过名"}) as r:
            self.assertEqual(r.status, 200)
        d = await self.create()
        self.assertEqual(await names(a, b, "改过名", d), ["改过名", a, b, d])
        for bad in ("x", [1], None):
            self.assertEqual(await arrange(bad), 400)
        (self.state / "order.json").write_text("坏的")
        self.assertCountEqual(await names(a, b, "改过名", d), [a, b, "改过名", d])

    async def why_not(self, folder):
        try:
            open(f"{folder}/x", "xb")
        except OSError as e:
            return {PermissionError: "没有权限", FileNotFoundError: "已经不在了"}.get(type(e)) or f"不行：{e.strerror}"

    @staticmethod
    def exists(path, wanted=True):
        async def check():
            return path.exists() == wanted
        return check

    async def test_search(self):
        async def find(address, text, step="new", turn=False):
            async with self.http.post("/api/search", json={"session": address, "text": text, "step": step, "turn": turn}) as r:
                return (await r.json())["count"] if r.status == 200 else r.status
        name = await self.create()
        term = await self.attach(name)
        await term.type("seq 1 300; echo 'Foo.bar; 汉字 -x'\r")
        await term.expect("300")
        await asyncio.sleep(0.3)
        at = lambda: tmux("display-message", "-p", "-t", f"={name}:", "#{pane_in_mode} #{scroll_position} #{copy_cursor_line}").stdout.strip()
        self.assertEqual(await find(name, "299"), 1)
        self.assertEqual(at(), "1 0 299")
        self.assertEqual(await find(name, "15"), 13)  # 15、115、150–159、215（命令那行没有）
        self.assertTrue(at().endswith(" 215"), at())
        await find(name, "15", "older")
        self.assertTrue(at().endswith(" 159"), at())
        await find(name, "15", "older")
        self.assertTrue(at().endswith(" 158"), at())
        for step, turn, line in (("newer", True, 159), ("newer", False, 215), ("older", True, 159), ("older", False, 158)):
            await find(name, "15", step, turn)
            self.assertTrue(at().endswith(f" {line}"), f"{step} {line}: {at()}")
        self.assertGreater(await find(name, "foo.bar;"), 0)  # 小写不分大小写；结尾的分号
        self.assertGreater(await find(name, "汉字 -x"), 0)
        self.assertEqual(await find(name, "fooxbar"), 0)  # 点就是点
        self.assertGreater(await find(name, "-x'"), 0)
        self.assertEqual(await find(name, "", "stop"), 0)
        self.assertEqual(await find(name, "", "stop"), 0)
        self.assertTrue(at().startswith("0"), at())
        await term.type("echo back-$((1+1))\r")  # 退出以后照常能用
        await term.expect("back-2")
        self.assertEqual([await find("nope", "x"), await find(name, "a\nb"), await find(name, "x", "sideways")], [404, 400, 400])

    def test_watch(self):
        """看守的判断。每 2 秒一格：点是没动，X 是画面变了，_ 是回到提示符，k 是你按了键。"""
        def story(frames, program="claude"):
            watch, told, screen, touched = server.Watch(), [], 0, 0
            for i, frame in enumerate(frames):
                now = 1000 + 2 * i
                screen += frame in "Xk"
                touched = now if frame == "k" else touched
                if news := watch.look(now, None if frame == "_" else (7, program), screen, touched):
                    told.append((i, news["kind"], news["program"], news["seconds"]))
            return told
        self.assertEqual(story(".XXXXXXXX....."), [(11, "waiting", "claude", 14)])
        self.assertEqual(story(".XXXXXXXX.....XXXXXXXX....."), [(11, "waiting", "claude", 14), (24, "waiting", "claude", 14)])
        self.assertEqual(story(".XX.XX..XXXX....")[0][1], "waiting")  # 中间停一下不算停
        self.assertEqual(story(".XXX......"), [])  # 太短
        self.assertEqual(story(".kkkkkkkkkk......"), [])  # 是你在打字
        self.assertEqual(story(".kkkXXXXXXX....."), [(13, "waiting", "claude", 14)])
        self.assertEqual(story(".XXXXXXXX.....", "train.py"), [])  # 训练安静一会儿不是在等你
        self.assertEqual(story("_......._", "train.py"), [(8, "done", "train.py", 14)])
        self.assertEqual(story("_..._", "ls"), [])
        self.assertEqual(story("_.......k_", "vim"), [])  # 自己退出的

    async def test_news(self):
        """真的跑一个 11 秒的命令：没人按键，跑完了要说；有人来按了键，就收回。"""
        name = await self.create()
        tmux("send-keys", "-t", f"={name}:", "python3 -c 'import time; time.sleep(11)'", "Enter")

        async def told():
            return (await self.sessions())[name]["news"]
        self.assertIsNone(await told())
        self.assertTrue(await eventually(told, 18))
        news = await told()
        self.assertEqual((news["kind"], news["program"]), ("done", "python3"))  # macOS 上的 Python.app 也要叫回 python3
        term = await self.attach(name)
        await asyncio.sleep(1.1)
        await term.type("x")

        async def quiet():
            return await told() is None
        self.assertTrue(await eventually(quiet, 6))

    async def test_attach_command(self):
        tmux("new-session", "-d", "-s", "it's 我", sock=OUTSIDE_SOCKET)
        command = (await self.sessions())["tmux:it's 我"]["attach"]
        self.assertEqual(shlex.split(command), ["tmux", "-L", OUTSIDE_SOCKET, "attach", "-t", "it's 我"])

    # ----- 录像 -----

    async def cards(self, name):
        ws = await self.http.ws_connect("/ws", params={"session": name, "cols": 100, "rows": 30, "view": "cards"})
        self.addAsyncCleanup(ws.close)
        return ws

    async def read_log(self, ws, until, seconds=5):
        log, notes = bytearray(), []
        async with asyncio.timeout(seconds):
            while not until(log, notes):
                msg = await ws.receive()
                if isinstance(msg.data, str):
                    notes.append(msg.data)
                else:
                    if msg.data[0] == 1:
                        log += msg.data[1:]
                    await ws.send_json({"type": "ack", "bytes": len(msg.data) - 1})
        return bytes(log), notes

    async def test_log_has_marks_and_replays_the_same(self):
        name = await self.create()
        ws = await self.cards(name)
        await self.read_log(ws, lambda log, notes: b"7337;I" in log)
        await ws.send_bytes("printf '你%s\\n' 好; false\r".encode())
        log, _ = await self.read_log(ws, lambda log, notes: b"7337;P;1;" in log)
        self.assertRegex(log, rb"\x1b\]7337;C;[\d.]+;new;[\w+/=]+\x07")
        self.assertIn("你好".encode(), log)
        again, notes = await self.read_log(await self.cards(name), lambda log, notes: "live" in notes)
        self.assertIn(log.split(b"7337;C;")[1][:40], again)
        directory = self.state / "log" / (await self.sessions())[name]["log"]
        self.assertEqual((directory.stat().st_mode & 0o777, next(directory.iterdir()).stat().st_mode & 0o777), (0o700, 0o600))

    async def test_log_survives_flood_without_growing(self):
        name = await self.create()
        ws = await self.cards(name)
        await self.read_log(ws, lambda log, notes: b"7337;I" in log)
        await ws.send_bytes(b"yes 0123456789 | head -c 30000000; echo do''ne\r")
        await asyncio.sleep(0.5)

        async def finished():  # 这段时间页面一个字都不确认，像网断断续续时那样
            return (await self.sessions())[name]["command"] == "bash"

        self.assertTrue(await eventually(finished, 15))
        _, notes = await self.read_log(ws, lambda log, notes: b"done\r\n" in log[-4000:], 20)
        self.assertIn("gap", notes)
        log = (await self.sessions())[name]["log"]
        size = sum(f.stat().st_size for f in (self.state / "log" / log).iterdir())
        self.assertLess(size, 7 * 1024 * 1024)

    # ----- 布局 -----

    async def test_layout_round_trip_and_corrupt_file(self):
        async def get():
            async with self.http.get("/api/layout") as r:
                self.assertEqual(r.status, 200)
                return await r.json()

        self.assertIsNone(await get())
        layout = {"panels": {"term:中文": {"params": {"session": "中文"}}}}
        async with self.http.put("/api/layout", json=layout) as r:
            self.assertEqual(r.status, 204)
        self.assertEqual(await get(), layout)
        for body, status in ((b"[1]", 400), (b"{oops", 400), (json.dumps({"x": "y" * server.LAYOUT_MAX}).encode(), 413)):
            async with self.http.put("/api/layout", data=body) as r:
                self.assertEqual(r.status, status)
        self.assertEqual(await get(), layout)
        (self.state / "layout.json").write_text('{"panels": ')
        self.assertIsNone(await get())

    # ----- 谁能进来 -----

    async def status(self, method, path, **headers):
        async with aiohttp.request(method, f"http://{self.host}{path}", headers=headers) as r:
            return r.status

    async def test_host_and_origin_are_enforced(self):
        good = f"http://{self.host}"
        self.assertEqual(await self.status("GET", "/"), 200)
        self.assertEqual(await self.status("GET", "/", Host="evil.example"), 403)
        self.assertEqual(await self.status("GET", "/static/app.js", Host="evil.example"), 403)
        self.assertEqual(await self.status("DELETE", "/api/sessions/none", Origin=good), 204)
        self.assertEqual(await self.status("DELETE", "/api/sessions/none"), 403)
        self.assertEqual(await self.status("POST", "/api/sessions", Origin="http://evil.example"), 403)
        for origin in ({}, {"Origin": "http://evil.example"}, {"Origin": "null"}):
            async with aiohttp.ClientSession() as http:
                with self.assertRaises(aiohttp.WSServerHandshakeError) as caught:
                    await http.ws_connect(f"http://{self.host}/ws?session=x", headers=origin)
                self.assertEqual(caught.exception.status, 403)

    async def test_headers(self):
        async with self.http.get("/") as r:
            self.assertEqual(r.headers["X-Frame-Options"], "DENY")
            self.assertEqual(r.headers["Cache-Control"], "no-cache")

    async def test_other_users_are_rejected(self):
        # 变不成别的用户，就反过来让 server 以为自己是别的用户
        proc, port = start_server(self.tmp.name, "os.getuid = lambda: 4242")
        try:
            for path in ("/", "/static/app.js", "/api/sessions", "/ws"):
                async with aiohttp.request("GET", f"http://127.0.0.1:{port}{path}") as r:
                    self.assertEqual(r.status, 403, path)
        finally:
            proc.terminate()
            proc.wait(10)

    @unittest.skipIf(MAC, "macOS 把它当成普通的 IPv4 连接，查得到主人")
    async def test_unidentifiable_client_is_rejected(self):
        # 从 IPv6 socket 连过来的不在 /proc/net/tcp 里，查不到主人
        def request():
            with socket.create_connection(("::ffff:127.0.0.1", self.port)) as s:
                s.sendall(f"GET / HTTP/1.1\r\nHost: {self.host}\r\n\r\n".encode())
                return s.recv(100)

        self.assertIn(b" 403 ", await asyncio.to_thread(request))


@unittest.skipUnless(sso, "--lan 要靠 Port Board，旁边没有")
class LanTest(unittest.IsolatedAsyncioTestCase):
    """从本机真实的局域网地址连进来，走 https + 统一登录那条路。登录流程本身在 portboard/tests/test_sso.py 里测。"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.state = Path(cls.tmp.name)
        cls.proc, cls.port = start_server(cls.tmp.name, args=["--lan"])
        cls.host = subprocess.run(["hostname", "-I"], capture_output=True, text=True).stdout.split()[0] + f":{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(10)
        cls.tmp.cleanup()

    async def asyncSetUp(self):
        self.http = aiohttp.ClientSession(
            f"https://{self.host}", headers={"Origin": f"https://{self.host}"},
            connector=aiohttp.TCPConnector(ssl=False), cookie_jar=aiohttp.CookieJar(unsafe=True))
        self.addAsyncCleanup(self.http.close)

    def signed_in(self):
        return {"Cookie": f"{sso.HTTPS_COOKIE}={sso.issue(sso.load()['https_key'], 60)}"}

    async def test_nothing_without_login(self):
        async with self.http.get("/", allow_redirects=False) as r:
            self.assertEqual(r.status, 303)
            self.assertIn(f":{sso.load()['login_port']}/login?next=https://", unquote(r.headers["Location"]))
        for method, path in [("GET", "/api/sessions"), ("POST", "/api/sessions"), ("GET", "/api/layout"), ("DELETE", "/api/sessions/x"),
                             ("GET", "/static/app.js"), ("GET", "/nope")]:
            async with self.http.request(method, path) as r:
                self.assertEqual(r.status, 401, path)
        with self.assertRaises(aiohttp.WSServerHandshakeError) as caught:
            await self.http.ws_connect("/ws?session=x")
        self.assertEqual(caught.exception.status, 401)

    async def test_login_does_not_relax_host_and_origin(self):
        async with self.http.get("/api/sessions", headers=self.signed_in()) as r:
            self.assertEqual(r.status, 200)
        async with self.http.get("/api/sessions", headers={**self.signed_in(), "Host": "evil.example.com"}) as r:
            self.assertEqual(r.status, 403)
        with self.assertRaises(aiohttp.WSServerHandshakeError):
            await self.http.ws_connect("/ws?session=x", headers={**self.signed_in(), "Origin": "https://evil.example.com"})

    async def test_plain_http_only_redirects(self):
        async with aiohttp.ClientSession() as http:
            async with http.get(f"http://{self.host}/?a=1", allow_redirects=False) as r:
                self.assertEqual((r.status, r.headers["Location"]), (307, f"https://{self.host}/?a=1"))

    async def test_loopback_still_needs_no_password(self):
        async with aiohttp.ClientSession() as http:
            async with http.get(f"http://127.0.0.1:{self.port}/api/sessions") as r:
                self.assertEqual(r.status, 200)

    async def test_idle_and_garbage_connections_do_not_block_others(self):
        address = tuple(self.host.split(":"))
        idle = [socket.create_connection(address) for _ in range(20)]
        for i, conn in enumerate(idle[:10]):
            conn.sendall(b"\x16garbage" if i % 2 else b"\xff\r\n")
        async with asyncio.timeout(3), self.http.get("/api/sessions", headers=self.signed_in()) as r:
            self.assertEqual(r.status, 200)
        for conn in idle:
            conn.close()

    async def test_other_tailnet_address_is_closed(self):
        addresses = subprocess.run(["hostname", "-I"], capture_output=True, text=True).stdout.split()
        tailnet = next((a for a in addresses if a.startswith("100.")), None)
        if not tailnet:
            self.skipTest("这台机器的网卡上没有 tailnet 地址")
        _, writer = await asyncio.wait_for(asyncio.open_connection(tailnet, self.port), 2)
        writer.close()
        async with aiohttp.ClientSession() as http:
            with self.assertRaises(aiohttp.ClientError):
                await http.get(f"https://{tailnet}:{self.port}/", ssl=False)


class PasswordTest(unittest.IsolatedAsyncioTestCase):
    """自己的密码，不靠 Port Board。从本机真实的局域网地址连进来。"""

    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = Path(folder.name)

    def command(self, *args, text=None):
        done = subprocess.run([sys.executable, str(ROOT / "server.py"), "--state-dir", str(self.state), *args], input=text, capture_output=True, text=True, env={**os.environ, "LC_ALL": "C.UTF-8"})
        return done.stdout + done.stderr

    def start(self, *args):
        proc, self.port = start_server(str(self.state), args=["--lan", *args])
        self.addCleanup(lambda: (proc.terminate(), proc.wait(10)))
        self.address = server.login.addresses()[0]
        self.base = f"https://{self.address}:{self.port}"

    def visitor(self):
        http = aiohttp.ClientSession(self.base, headers={"Origin": self.base}, connector=aiohttp.TCPConnector(ssl=False), cookie_jar=aiohttp.CookieJar(unsafe=True))
        self.addAsyncCleanup(http.close)
        return http

    async def status(self, http, method, path, **kw):
        async with http.request(method, path, allow_redirects=False, **kw) as r:
            return r.status

    async def test_password(self):
        said = self.command("--lan", "--login", "password", "--check")
        password = re.search(r"Password: (\S+)", said)[1]
        self.assertRegex(password, r"^([a-z2-9]{4}-){3}[a-z2-9]{4}$")
        self.assertNotIn("Password:", self.command("--lan", "--login", "password", "--check"))  # 只显示一次
        self.assertNotIn(password, (self.state / "login.json").read_text())
        self.start("--login", "password")
        self.assertEqual({(self.state / name).stat().st_mode & 0o777 for name in ("login.json", "key.pem")}, {0o600})

        http = self.visitor()
        async with http.get("/", allow_redirects=False) as r:
            self.assertEqual((r.status, r.headers["Location"]), (303, "/login"))
        async with http.get("/login", headers={"Accept-Language": "zh-CN"}) as r:
            page = await r.text()
            self.assertIn("密码", page)
            self.assertNotIn("$", page.split("<script>")[0])
        for path in ("/api/sessions", "/static/app.js", "/login/x", "/ws?session=x"):
            self.assertEqual(await self.status(http, "GET", path), 401, path)
        # 错的要等一秒，而且一个地址一次只能试一个
        start = time.monotonic()
        wrong = await asyncio.gather(*(self.status(http, "POST", "/login", json={"password": p}) for p in ("", "x")))
        self.assertEqual(wrong, [403, 403])
        self.assertGreater(time.monotonic() - start, 1.9)
        self.assertEqual(await self.status(http, "POST", "/login", json={"password": 1}), 400)
        self.assertEqual(await self.status(http, "POST", "/login", json={"password": password}, headers={"Origin": "https://evil.example.com"}), 403)
        self.assertEqual(await self.status(http, "GET", "/api/sessions"), 401)

        async with http.post("/login", json={"password": password}) as r:
            self.assertEqual(r.status, 204)
            cookie = r.headers["Set-Cookie"]
            for word in ("__Host-webterm=", "HttpOnly", "Secure", "SameSite=Lax", "Path=/"):
                self.assertIn(word, cookie)
        self.assertEqual(await self.status(http, "GET", "/api/sessions"), 200)
        self.assertEqual(await self.status(http, "GET", "/api/sessions", headers={"Host": "evil.example.com"}), 403)
        expires, mark = cookie.split("=", 1)[1].split(";")[0].split(".")
        for forged in (f"{int(expires) + 1}.{mark}", f"1.{mark}", mark, "", f"{expires}."):
            self.assertEqual(await self.status(self.visitor(), "GET", "/api/sessions", headers={"Cookie": f"__Host-webterm={forged}"}), 401, forged)

        # 换密码：不用重启，登录过的都要重来
        self.assertIn("at least", self.command("--password", text="short\n"))
        self.assertEqual(await self.status(http, "GET", "/api/sessions"), 200)
        self.assertIn("Done", self.command("--password", text="我的新密码 123\n"))
        self.assertEqual(await self.status(http, "GET", "/api/sessions"), 401)
        self.assertEqual(await self.status(http, "POST", "/login", json={"password": password}), 403)
        self.assertEqual(await self.status(http, "POST", "/login", json={"password": "我的新密码 123"}), 204)
        self.assertEqual(await self.status(http, "GET", "/"), 200)
        # 直接敲 IP:端口 也能打开
        async with aiohttp.ClientSession() as plain:
            async with plain.get(self.base.replace("https", "http") + "/", allow_redirects=False) as r:
                self.assertEqual((r.status, r.headers["Location"]), (307, self.base + "/"))

    async def test_change_password_in_settings(self):
        password = re.search(r"Password: (\S+)", self.command("--lan", "--login", "password", "--check"))[1]
        self.start("--login", "password")
        phone, laptop = self.visitor(), self.visitor()
        for http in (phone, laptop):
            self.assertEqual(await self.status(http, "POST", "/login", json={"password": password}), 204)
        async with phone.get("/api/access") as r:
            access = await r.json()
        self.assertEqual((access["login"], access["local"]), ("password", False))
        self.assertIn(self.base + "/", [a["url"] for a in access["addresses"]])

        # 从别的设备改：要旧密码，新密码不能太短，Origin 要对
        self.assertEqual(await self.status(phone, "POST", "/api/password", json={"new": "新的密码 12345"}), 403)
        self.assertEqual(await self.status(phone, "POST", "/api/password", json={"current": "x", "new": "新的密码 12345"}), 403)
        self.assertEqual(await self.status(phone, "POST", "/api/password", json={"current": password, "new": "short"}), 400)
        self.assertEqual(await self.status(phone, "POST", "/api/password", json={"current": password, "new": 1}), 400)
        self.assertEqual(await self.status(phone, "POST", "/api/password", json={"current": password, "new": "新的密码 12345"},
                                           headers={"Origin": "https://evil.example.com"}), 403)
        self.assertEqual(await self.status(phone, "POST", "/api/password", json={"current": password, "new": "新的密码 12345"}), 204)
        self.assertEqual(await self.status(phone, "GET", "/api/sessions"), 200)  # 改的这台接着用
        self.assertEqual(await self.status(laptop, "GET", "/api/sessions"), 401)  # 别的要重新登录
        self.assertEqual(await self.status(laptop, "POST", "/login", json={"password": password}), 403)
        self.assertEqual(await self.status(laptop, "POST", "/login", json={"password": "新的密码 12345"}), 204)

        # 这台电脑自己不用旧密码，和它本来就不用登录一样
        local = f"http://127.0.0.1:{self.port}"
        async with aiohttp.ClientSession(local, headers={"Origin": local}) as here:
            async with here.get("/api/access") as r:
                self.assertTrue((await r.json())["local"])
            self.assertEqual(await self.status(here, "POST", "/api/password", json={"new": "本机改的 67890"}), 204)
        self.assertEqual(await self.status(laptop, "GET", "/api/sessions"), 401)
        self.assertEqual(await self.status(laptop, "POST", "/login", json={"password": "本机改的 67890"}), 204)

    async def test_password_cannot_change_without_one(self):
        self.start("--login", "none")
        http = self.visitor()
        async with http.get("/api/access") as r:
            self.assertEqual((await r.json())["login"], "none")
        self.assertEqual(await self.status(http, "POST", "/api/password", json={"new": "whatever 12345"}), 409)

    async def test_own_tailscale_is_listed(self):
        """用户态的 tailscaled 没有网卡，要问它自己。网卡上的 tailnet 是别的 tailscaled 的，不能混进来。"""
        tools = self.state / "bin"
        tools.mkdir()
        for name, does in {"ps": 'echo "/usr/sbin/tailscaled --state=x --socket=/run/system.sock"; echo "/usr/sbin/tailscaled --tun=userspace-networking --socket=/tmp/own.sock --port=0"',
                           "tailscale": '[ "$*" = "--socket=/tmp/own.sock ip -4" ] && echo 100.64.1.2 || echo 100.64.9.9'}.items():
            (tools / name).write_text(f"#!/bin/sh\n{does}\n")
            (tools / name).chmod(0o755)
        with mock.patch.dict(os.environ, PATH=f"{tools}:{os.environ['PATH']}"):
            self.start("--login", "none")
            self.assertIn("http://100.64.1.2:", self.command("--check"))
            async with self.visitor().get("/api/access") as r:
                found = (await r.json())["addresses"]
        self.assertIn({"url": f"http://100.64.1.2:{self.port}/", "tailscale": True}, found)
        self.assertNotIn("100.64.9.9", str(found))

    async def test_tailscale_address_works_too(self):
        tailnet = next((a for a in server.login.addresses() if a.startswith("100.")), None)
        if not tailnet:
            self.skipTest("这台机器的网卡上没有 tailnet 地址")
        self.start("--login", "password")
        async with aiohttp.ClientSession() as http, http.get(f"https://{tailnet}:{self.port}/login", ssl=False) as r:
            self.assertEqual(r.status, 200)

    async def test_no_login(self):
        self.assertIn("No password", self.command("--lan", "--login", "none", "--check"))
        self.start("--login", "none")
        http = self.visitor()
        self.assertEqual(await self.status(http, "GET", "/api/sessions"), 200)
        self.assertEqual(await self.status(http, "POST", "/api/mkdir", json={}, headers={"Origin": "https://evil.example.com"}), 403)
        self.assertIn("--lan", self.command("--login", "none", "--check"))


class PureTest(unittest.TestCase):
    @unittest.skipUnless(MAC, "只有 macOS 的 python3 会换成 Python.app 再跑")
    def test_framework_python_keeps_its_name(self):
        app = "/Library/Developer/CommandLineTools/Library/Frameworks/Python3.framework/Versions/3.9/Resources/Python.app/Contents/MacOS/Python"
        self.assertEqual(server.macos.plain_argv([app, "train.py", "--epochs", "3"]), ["python3", "train.py", "--epochs", "3"])
        self.assertEqual(server.macos.plain_argv(["/usr/bin/vim", "x"]), ["/usr/bin/vim", "x"])
        with mock.patch.object(server, "terminal_group", return_value=7), mock.patch.object(server.macos.psutil, "Process") as process:
            process.return_value.cmdline.return_value = [app, "train.py"]
            self.assertEqual(server.foreground(1), (7, "train.py"))

    def test_https_redirect_ignores_junk(self):
        for head in (b"", b"\xff\xfe", b"POST / HTTP/1.1\r\nHost: a\r\n\r\n", b"GET / HTTP/1.1\r\n\r\n",
                     b"GET / HTTP/1.1\r\nHost: evil.example.com\r\n\r\n"):
            self.assertEqual(server.https_redirect(head), b"", head)

    def test_tcp_owner(self):
        table = """\
  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 0100007F:2276 0100007F:C001 01 00000000:00000000 00:00000000 00000000  1000        0 1
   1: 0100007F:C001 0100007F:2276 01 00000000:00000000 00:00000000 00000000  1001        0 2
"""
        ours = ("127.0.0.1", 0x2276)
        self.assertEqual(server.tcp_owner(table, ("127.0.0.1", 0xC001), ours), 1001)
        self.assertIsNone(server.tcp_owner(table, ("127.0.0.1", 0xC002), ours))

    def test_host_allowed(self):
        for host in ("127.0.0.1:8822", "100.100.1.2", "[::1]:8822", "localhost:8822", "mybox:8822", "MyBox.tail1.ts.net"):
            self.assertTrue(server.host_allowed(host), host)
        for host in ("", "evil.com", "evil.com:8822", "127.0.0.1.nip.io", "ts.net.evil.com", "evilts.net", "a@b", ":80", "x:notaport"):
            self.assertFalse(server.host_allowed(host), host)

    def test_same_origin(self):
        for origin, host in (("http://a:8822", "a:8822"), ("https://a.ts.net", "a.ts.net"), ("https://a.ts.net", "a.ts.net:443"),
                             ("http://A:80", "a")):
            self.assertTrue(server.same_origin(origin, host), (origin, host))
        for origin, host in (("", "a"), ("null", "a"), ("http://a", "a:8822"), ("https://a", "a:80"), ("http://b:8822", "a:8822"),
                             ("ftp://a", "a"), ("http://a:x", "a")):
            self.assertFalse(server.same_origin(origin, host), (origin, host))


if __name__ == "__main__":
    unittest.main()
