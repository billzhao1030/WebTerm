"""系统监控：CPU、内存、显卡、进程、磁盘、网络。直接读 /proc 和 nvidia-smi，只用标准库。

有人看才采得勤：监控露在眼前时每秒采一次，几个人同时看也只采一份；只有侧栏的小数字时每 GLANCE 秒；
一个网页都没开时每 IDLE 秒记一个点，打开还能看到刚才这十分钟。进程表最费事，只有监控露着才算。
"""

import asyncio
import os
import pwd
import shutil
import socket
import subprocess
import sys
import time
from collections import deque
from pathlib import Path

WINDOW = 600  # 曲线画多长，秒
IDLE = 60  # 没人看时多久记一次
GLANCE = 15  # 侧栏的小数字多久换一次，和 static/monitor.js 里的一致
FRESH = 0.9  # 这么新的就不用再采
PROCS_EVERY = 3  # 进程表多久重算一次
TOP = 12  # 按 CPU、按内存各取几个
CLK_TCK = os.sysconf("SC_CLK_TCK")
PAGE_SIZE = os.sysconf("SC_PAGE_SIZE")
NVIDIA_SMI = shutil.which("nvidia-smi")
MB, GB = 2**20, 2**30


def cpu_times():
    """[合计, cpu0, cpu1, ...]，每个是 (总共, 空闲)。"""
    rows = []
    with open("/proc/stat") as f:
        for line in f:
            if not line.startswith("cpu"):
                break
            user, nice, system, idle, iowait, *rest = map(int, line.split()[1:9])  # 后面的 guest 已经算在 user 里
            rows.append((user + nice + system + idle + iowait + sum(rest), idle + iowait))
    return rows


def busy(before, after):
    total, idle = after[0] - before[0], after[1] - before[1]
    return round(min(100, max(0, 100 * (1 - idle / total))), 1) if total > 0 else 0


def memory():
    with open("/proc/meminfo") as f:
        kb = {key: int(value.split()[0]) for key, value in (line.split(":", 1) for line in f)}
    return {"total": kb["MemTotal"] / 1024, "used": (kb["MemTotal"] - kb["MemAvailable"]) / 1024,
            "cached": (kb.get("Cached", 0) + kb.get("Buffers", 0)) / 1024,
            "swap_total": kb.get("SwapTotal", 0) / 1024, "swap_used": (kb.get("SwapTotal", 0) - kb.get("SwapFree", 0)) / 1024}


def traffic():
    """(收, 发) 字节数，不算本机自己和容器的网卡。"""
    down = up = 0
    with open("/proc/net/dev") as f:
        for line in f.readlines()[2:]:
            name, data = line.split(":", 1)
            if name.strip() == "lo" or name.strip().startswith(("docker", "veth", "br-")):
                continue
            fields = data.split()
            down, up = down + int(fields[0]), up + int(fields[8])
    return down, up


def disks():
    found = {}
    for path in ("/", str(Path.home())):
        try:
            st = os.statvfs(path)
        except OSError:
            continue
        used, free = (st.f_blocks - st.f_bfree) * st.f_frsize, st.f_bavail * st.f_frsize
        if used + free:  # 和 df 一样：留给 root 的那部分不算
            found.setdefault((st.f_blocks, st.f_bfree), {"path": path, "used": used / GB, "free": free / GB, "pct": round(100 * used / (used + free), 1)})
    return list(found.values())


def user_name(uid):
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def describe(pid):
    """(短名字, 完整命令)"""
    try:
        argv = [a for a in Path(f"/proc/{pid}/cmdline").read_bytes().decode(errors="replace").split("\0") if a]
        if not argv:
            name = Path(f"/proc/{pid}/comm").read_text().strip()
            return name, f"[{name}]"
    except OSError:
        return f"pid {pid}", ""
    program = os.path.basename(argv[0].split(" --")[0])  # Chrome 把整条命令行都写进了第一项
    label = program
    if program.startswith("python") and argv[1:2] == ["-m"] and len(argv) > 2:
        label = f"python -m {argv[2]}"
    elif program.startswith("python") or program in ("node", "bash", "sh"):
        script = next((a for a in argv[1:] if not a.startswith("-")), "")
        label = f"{program} {os.path.basename(script)}".strip()
    return label[:60], " ".join(argv)[:400]


def process_table():
    """pid → (用掉的 CPU 时间, 内存字节, uid)"""
    table = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            text = Path(f"/proc/{pid}/stat").read_text()
            fields = text[text.rfind(")") + 2:].split()  # 程序名里可以有空格和括号
            table[int(pid)] = int(fields[11]) + int(fields[12]), int(fields[21]) * PAGE_SIZE, os.stat(f"/proc/{pid}").st_uid
        except OSError:  # 刚好退出了
            continue
    return table


def smi(*args):
    if not NVIDIA_SMI:
        return ""
    try:
        return subprocess.run([NVIDIA_SMI, *args], capture_output=True, text=True, timeout=3, check=True).stdout
    except (subprocess.SubprocessError, OSError):
        return ""


def number(text):
    try:
        return float(text)
    except ValueError:  # [N/A]
        return None


def gpus():
    out = smi("--query-gpu=index,name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw,power.limit,fan.speed", "--format=csv,noheader,nounits")
    found = []
    for line in out.splitlines():
        index, name, *values = [part.strip() for part in line.split(",")]
        util, used, total, temp, power, limit, fan = map(number, values)
        found.append({"index": int(index), "name": name, "util": util or 0, "used": used or 0, "total": total or 0,
                      "mem": round(100 * (used or 0) / total, 1) if total else 0, "temp": temp, "power": power, "limit": limit, "fan": fan})
    return found


def gpu_processes():
    """谁占着显存。pmon 连画图的（EGL）也列出来，compute-apps 查不到那些。"""
    found = {}
    for line in smi("pmon", "-c", "1", "-s", "m").splitlines():
        fields = line.split()
        if line.lstrip().startswith("#") or len(fields) < 4 or not fields[1].isdigit() or not fields[3].isdigit():
            continue
        gpu, pid, kind, mb = int(fields[0]), int(fields[1]), fields[2], int(fields[3])
        row = found.setdefault(pid, {"pid": pid, "mb": 0, "kind": kind, "gpus": []})
        row["mb"] += mb
        row["gpus"].append(gpu)
    for pid, row in found.items():
        row["label"], row["command"] = describe(pid)
        try:
            row["user"] = user_name(os.stat(f"/proc/{pid}").st_uid)
        except (OSError, ValueError):
            row["user"] = "?"
    return sorted(found.values(), key=lambda row: -row["mb"])


def cpu_model():
    with open("/proc/cpuinfo") as f:
        return next((line.split(":", 1)[1].strip() for line in f if line.startswith("model name")), "")


def uptime():
    return float(Path("/proc/uptime").read_text().split()[0])


if sys.platform == "darwin":
    from .darwin import cpu_model, cpu_times, describe, memory, process_table, traffic, uptime  # noqa: F811


class Work:
    """盯一张显卡：忙了好一阵，然后停了，就记一笔。训练跑完、报错退出、卡住，都是这个样子。"""

    BUSY, LONG, QUIET = 10, 600, 170  # 使用率 %；忙了这么多秒才算数；停了这么多秒才算停（存档、验证也会停一下）

    def __init__(self):
        self.started = self.paused = self.stopped = None
        self.memory = 0

    def look(self, now, util, memory):
        if util >= self.BUSY:
            self.started, self.paused, self.memory = self.started or now, None, max(self.memory, memory)
        elif self.started:
            self.paused = self.paused or now
            if now - self.paused >= self.QUIET:
                if self.paused - self.started >= self.LONG:
                    self.stopped = {"at": int(self.paused), "seconds": round(self.paused - self.started), "held": memory > self.memory / 2}
                self.started, self.paused, self.memory = None, None, 0


class Monitor:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.latest = None
        self.history = deque()
        self.cpu, self.net = cpu_times(), (time.time(), *traffic())
        self.procs = (0, {})  # 上次看进程的时间和结果
        self.top, self.on_gpu = [], []
        self.work = {}  # 第几张显卡 → Work
        self.about = {"host": socket.gethostname(), "cpu": cpu_model()}

    async def keep(self, app):
        """服务开着的时候一直记；给 aiohttp 的 cleanup_ctx 用。"""
        async def idle():
            while True:
                try:
                    await self.sample(IDLE / 2)
                except Exception as e:  # 偶尔一次读不出来，不该从此不记了
                    print(f"system monitor: {e!r}", flush=True)
                await asyncio.sleep(IDLE)
        task = asyncio.create_task(idle())
        yield
        task.cancel()

    async def sample(self, fresh=FRESH, processes=False):
        """最近一次的结果；比 fresh 秒还旧就现采。"""
        async with self.lock:  # 几个人同时要，只采一次
            if not self.latest or time.time() - self.latest["ts"] > fresh:
                await asyncio.to_thread(self.measure)
            if processes and time.time() - self.procs[0] > PROCS_EVERY:
                await asyncio.to_thread(self.measure_processes)
            return self.latest

    def measure(self):
        cpu, now, (down, up) = cpu_times(), time.time(), traffic()
        before, down_before, up_before = self.net
        cores = [busy(*pair) for pair in zip(self.cpu, cpu)]
        self.cpu, self.net = cpu, (now, down, up)
        mem, cards = memory(), gpus()
        seconds = max(now - before, 0.001)
        self.latest = {**self.about, "ts": now, "cores": cores[1:], "load": os.getloadavg(), "uptime": uptime(),
                       "memory": mem, "gpus": cards, "disks": disks()}
        self.history.append({"ts": now, "cpu": cores[0], "mem": round(100 * mem["used"] / mem["total"], 1), "gpus": [[g["util"], g["mem"]] for g in cards],
                             "down": max(0, down - down_before) / seconds, "up": max(0, up - up_before) / seconds})
        for card in cards:
            self.work.setdefault(card["index"], Work()).look(now, card["util"], card["mem"])
        while self.history[0]["ts"] < now - WINDOW - IDLE:
            self.history.popleft()

    def measure_processes(self):
        since, before = self.procs
        if time.time() - since > 4 * PROCS_EVERY:  # 好久没看了，拿那时候的来比，算出来的是这么久的平均
            since, before = time.time(), process_table()
            time.sleep(0.3)
        now, table = time.time(), process_table()
        self.procs = now, table
        rows = [(pid, max(0, 100 * (used - before.get(pid, (0,))[0]) / CLK_TCK / (now - since)), size, uid) for pid, (used, size, uid) in table.items()]
        chosen = {row[0]: row for key in (1, 2) for row in sorted(rows, key=lambda row: -row[key])[:TOP]}
        self.top = []
        for pid, cpu, size, uid in chosen.values():
            label, command = describe(pid)
            self.top.append({"pid": pid, "cpu": round(cpu, 1), "mb": size / MB, "user": user_name(uid), "label": label, "command": command})
        self.on_gpu = gpu_processes()

    async def full(self, since):
        """整个面板要的。since 之前的点页面已经有了。"""
        latest = await self.sample(processes=True)
        return {**latest, "window": WINDOW, "history": [point for point in self.history if point["ts"] > since], "top": self.top, "gpu_processes": self.on_gpu}

    async def brief(self, fresh):
        """侧栏底下那一条，和提醒要看的。fresh 是假的就给现成的，不为它多采一次。"""
        await self.sample(GLANCE - 1 if fresh else 2 * IDLE)  # 开着几个网页也只采一份
        point = self.history[-1]
        card = max(point["gpus"], default=None)  # 有几张卡就看最忙的那张
        return {"cpu": point["cpu"], "mem": point["mem"], "gpu": card and card[0], "vram": card and card[1], "disk": max((d["pct"] for d in self.latest["disks"]), default=0),
                "stopped": max((w.stopped for w in self.work.values() if w.stopped), key=lambda s: s["at"], default=None)}
