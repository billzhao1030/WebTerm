#!/usr/bin/env python3
"""sysmon —— 本机资源监控（CPU / 内存 / GPU / 进程 / 磁盘 / 网络）。

从 AgentCanvas 的 Monitor 页拆出来的独立版：不依赖 AgentCanvas 前后端，纯标准库，
数据直接读 /proc 和 nvidia-smi。

    python3 server.py                     # 0.0.0.0:5175
    python3 server.py --port 9000
    python3 server.py --host 127.0.0.1    # 只给本机

接口：
    GET /              页面
    GET /api/now       最新一次完整采样
    GET /api/history   最近的精简历史（?n=600，默认 600 个点）

采样节奏：有人开着页面（30 秒内有请求）每秒一次；没人看时每 10 秒一次，
所以常驻也几乎不花钱。GPU 进程表和 top 进程每 3 秒刷新一次。
"""

from __future__ import annotations

import argparse
import json
import os
import pwd
import shutil
import socket
import subprocess
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
INDEX = ROOT / "index.html"
NVIDIA_SMI = shutil.which("nvidia-smi")
CLK_TCK = os.sysconf("SC_CLK_TCK")
PAGE_SIZE = os.sysconf("SC_PAGE_SIZE")
HISTORY_LEN = 600
ACTIVE_WINDOW_S = 30.0
DISKS = ["/", str(Path.home())]


# ---------- /proc readers ----------


def read_cpu_times() -> list[list[int]]:
    """[total, cpu0, cpu1, ...] each as the raw jiffy fields from /proc/stat."""
    rows = []
    with open("/proc/stat") as f:
        for line in f:
            if not line.startswith("cpu"):
                break
            rows.append([int(x) for x in line.split()[1:]])
    return rows


def cpu_pct(prev: list[int], cur: list[int]) -> float:
    idle_p = prev[3] + (prev[4] if len(prev) > 4 else 0)
    idle_c = cur[3] + (cur[4] if len(cur) > 4 else 0)
    tot = sum(cur) - sum(prev)
    return 0.0 if tot <= 0 else max(0.0, min(100.0, 100.0 * (1 - (idle_c - idle_p) / tot)))


def read_meminfo() -> dict[str, int]:
    out = {}
    with open("/proc/meminfo") as f:
        for line in f:
            k, v = line.split(":", 1)
            out[k] = int(v.split()[0])  # kB
    return out


def read_net() -> tuple[int, int]:
    rx = tx = 0
    with open("/proc/net/dev") as f:
        for line in f.readlines()[2:]:
            name, data = line.split(":", 1)
            name = name.strip()
            if name == "lo" or name.startswith(("docker", "veth", "br-")):
                continue
            p = data.split()
            rx += int(p[0])
            tx += int(p[8])
    return rx, tx


def read_disks() -> list[dict]:
    out, seen = [], set()
    for path in DISKS:
        try:
            st = os.statvfs(path)
        except OSError:
            continue
        key = (st.f_blocks, st.f_bfree)
        if key in seen:
            continue
        seen.add(key)
        total = st.f_blocks * st.f_frsize
        free = st.f_bavail * st.f_frsize
        used = total - st.f_bfree * st.f_frsize
        out.append({"path": path, "total_gb": round(total / 2**30, 1), "used_gb": round(used / 2**30, 1),
                    "free_gb": round(free / 2**30, 1), "pct": round(100 * used / total, 1) if total else 0})
    return out


_users: dict[int, str] = {}


def user_of(uid: int) -> str:
    if uid not in _users:
        try:
            _users[uid] = pwd.getpwuid(uid).pw_name
        except KeyError:
            _users[uid] = str(uid)
    return _users[uid]


def proc_label(pid: int) -> tuple[str, str]:
    """(short label, full command line) for a pid; best effort."""
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
        argv = [a for a in raw.decode(errors="replace").split("\0") if a]
    except OSError:
        return (f"pid {pid}", "")
    if not argv:
        try:
            comm = Path(f"/proc/{pid}/comm").read_text().strip()
        except OSError:
            comm = f"pid {pid}"
        return (comm, f"[{comm}]")
    full = " ".join(argv)
    exe = os.path.basename(argv[0])
    label = exe
    if exe.startswith("python") and len(argv) > 1:
        if argv[1] == "-m" and len(argv) > 2:
            label = f"python -m {argv[2]}"
        else:
            script = next((a for a in argv[1:] if not a.startswith("-")), "")
            label = f"python {os.path.basename(script)}" if script else exe
    elif exe in ("node", "bash", "sh") and len(argv) > 1:
        label = f"{exe} {os.path.basename(next((a for a in argv[1:] if not a.startswith('-')), ''))}".strip()
    if "--class" in argv:
        i = argv.index("--class")
        if i + 1 < len(argv):
            label = argv[i + 1]
    return (label[:60], full[:400])


def read_procs() -> dict[int, tuple[int, int, int]]:
    """pid -> (cpu jiffies, rss bytes, uid)."""
    out = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open(f"/proc/{d}/stat") as f:
                s = f.read()
            fields = s[s.rfind(")") + 2:].split()
            jiff = int(fields[11]) + int(fields[12])
            rss = int(fields[21]) * PAGE_SIZE
            uid = os.stat(f"/proc/{d}").st_uid
            out[int(d)] = (jiff, rss, uid)
        except (OSError, IndexError, ValueError):
            continue
    return out


# ---------- GPU ----------


def _smi(args: list[str], timeout: float = 2.0) -> str | None:
    if NVIDIA_SMI is None:
        return None
    try:
        return subprocess.run([NVIDIA_SMI, *args], capture_output=True, text=True, timeout=timeout, check=True).stdout
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError, OSError):
        return None


def _num(x: str) -> float | None:
    try:
        return float(x)
    except ValueError:
        return None


def read_gpus() -> list[dict]:
    out = _smi(["--query-gpu=index,name,utilization.gpu,memory.used,memory.total,temperature.gpu,"
                "power.draw,power.limit,fan.speed", "--format=csv,noheader,nounits"])
    gpus = []
    for line in (out or "").strip().splitlines():
        p = [x.strip() for x in line.split(",")]
        if len(p) < 9:
            continue
        used, total = _num(p[3]) or 0, _num(p[4]) or 0
        gpus.append({"index": int(p[0]), "name": p[1], "util_pct": _num(p[2]) or 0.0,
                     "mem_used_mb": int(used), "mem_total_mb": int(total),
                     "mem_pct": round(100 * used / total, 1) if total else 0.0,
                     "temp_c": _num(p[5]), "power_w": _num(p[6]), "power_limit_w": _num(p[7]),
                     "fan_pct": _num(p[8])})
    return gpus


def read_gpu_procs() -> list[dict]:
    """Per-process VRAM. `pmon` also lists graphics (EGL) contexts, which the
    compute-apps query misses — habitat renders that way."""
    out = _smi(["pmon", "-c", "1", "-s", "m"], timeout=3.0)
    mem: dict[int, int] = {}
    ctx: dict[int, str] = {}
    gpu_of: dict[int, set] = {}
    if out is not None:
        for line in out.splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            p = line.split()
            if len(p) < 4:
                continue
            try:
                pid, fb = int(p[1]), int(p[3])
            except ValueError:
                continue
            mem[pid] = mem.get(pid, 0) + fb
            ctx[pid] = p[2]
            gpu_of.setdefault(pid, set()).add(p[0])
    else:
        q = _smi(["--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"]) or ""
        for line in q.strip().splitlines():
            p = [x.strip() for x in line.split(",")]
            try:
                mem[int(p[0])] = mem.get(int(p[0]), 0) + int(p[1])
                ctx[int(p[0])] = "C"
            except (ValueError, IndexError):
                continue
    rows = []
    for pid, mb in mem.items():
        label, full = proc_label(pid)
        try:
            uid = os.stat(f"/proc/{pid}").st_uid
            user = user_of(uid)
        except OSError:
            user = "?"
        rows.append({"pid": pid, "mem_mb": mb, "ctx": ctx.get(pid, "?"), "gpus": sorted(gpu_of.get(pid, [])),
                     "user": user, "label": label, "cmd": full})
    rows.sort(key=lambda r: r["mem_mb"], reverse=True)
    return rows


# ---------- sampler ----------


class Sampler:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.latest: dict | None = None
        self.history: deque = deque(maxlen=HISTORY_LEN)
        self.last_request = 0.0
        self._cpu_prev = read_cpu_times()
        self._net_prev = (time.time(), *read_net())
        self._proc_prev: tuple[float, dict] = (time.time(), read_procs())
        self._slow_at = 0.0
        self._gpu_procs: list[dict] = []
        self._top: list[dict] = []
        self.hostname = socket.gethostname()
        self.cpu_model = self._cpu_model()

    @staticmethod
    def _cpu_model() -> str:
        try:
            for line in open("/proc/cpuinfo"):
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
        except OSError:
            pass
        return ""

    def touch(self) -> None:
        self.last_request = time.time()

    def active(self) -> bool:
        return time.time() - self.last_request < ACTIVE_WINDOW_S

    def _top_procs(self, ncpu: int) -> list[dict]:
        t0, prev = self._proc_prev
        now, cur = time.time(), read_procs()
        dt = max(now - t0, 1e-3)
        self._proc_prev = (now, cur)
        rows = []
        for pid, (jiff, rss, uid) in cur.items():
            pj = prev.get(pid, (jiff, 0, 0))[0]
            cpu = 100.0 * (jiff - pj) / CLK_TCK / dt
            rows.append((pid, cpu, rss, uid))
        by_cpu = sorted(rows, key=lambda r: r[1], reverse=True)[:12]
        by_mem = sorted(rows, key=lambda r: r[2], reverse=True)[:12]
        pick = {r[0]: r for r in by_cpu + by_mem}
        out = []
        for pid, cpu, rss, uid in pick.values():
            label, full = proc_label(pid)
            out.append({"pid": pid, "cpu_pct": round(cpu, 1), "rss_mb": round(rss / 2**20), "user": user_of(uid),
                        "label": label, "cmd": full})
        return out

    def sample(self) -> dict:
        cur = read_cpu_times()
        total = cpu_pct(self._cpu_prev[0], cur[0])
        cores = [round(cpu_pct(a, b), 1) for a, b in zip(self._cpu_prev[1:], cur[1:])]
        self._cpu_prev = cur
        mi = read_meminfo()
        mem_total, mem_avail = mi.get("MemTotal", 0), mi.get("MemAvailable", 0)
        swap_total, swap_free = mi.get("SwapTotal", 0), mi.get("SwapFree", 0)
        t, rx, tx = time.time(), *read_net()
        t0, rx0, tx0 = self._net_prev
        self._net_prev = (t, rx, tx)
        dt = max(t - t0, 1e-3)
        now = time.time()
        if now >= self._slow_at:
            self._slow_at = now + 3.0
            self._gpu_procs = read_gpu_procs()
            self._top = self._top_procs(len(cores))
        try:
            load = [round(float(x), 2) for x in open("/proc/loadavg").read().split()[:3]]
            uptime = float(open("/proc/uptime").read().split()[0])
        except OSError:
            load, uptime = [0, 0, 0], 0
        gpus = read_gpus()
        s = {
            "ts": now, "host": self.hostname, "cpu_model": self.cpu_model, "uptime_s": uptime,
            "cpu_pct": round(total, 1), "cpu_cores": cores, "load": load,
            "mem_total_mb": mem_total // 1024, "mem_used_mb": (mem_total - mem_avail) // 1024,
            "mem_pct": round(100 * (mem_total - mem_avail) / mem_total, 1) if mem_total else 0,
            "mem_cached_mb": (mi.get("Cached", 0) + mi.get("Buffers", 0)) // 1024,
            "swap_total_mb": swap_total // 1024, "swap_used_mb": (swap_total - swap_free) // 1024,
            "net_rx_bps": max(0, (rx - rx0) / dt), "net_tx_bps": max(0, (tx - tx0) / dt),
            "disks": read_disks(), "gpus": gpus, "gpu_procs": self._gpu_procs, "top": self._top,
        }
        h = {"ts": now, "cpu": s["cpu_pct"], "mem": s["mem_pct"],
             "gpu": [[g["util_pct"], g["mem_pct"]] for g in gpus],
             "rx": s["net_rx_bps"], "tx": s["net_tx_bps"]}
        with self.lock:
            self.latest = s
            self.history.append(h)
        return s

    def run_forever(self) -> None:
        while True:
            t = time.time()
            try:
                self.sample()
            except Exception as e:  # a bad tick is not worth the process
                print("sample failed:", e, flush=True)
            period = 1.0 if self.active() else 10.0
            time.sleep(max(0.05, period - (time.time() - t)))


SAMPLER: Sampler


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a) -> None:
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        u = urlparse(self.path)
        if u.path in ("/", "/index.html"):
            self._send(200, INDEX.read_bytes(), "text/html; charset=utf-8")
            return
        if u.path == "/api/now":
            was_idle = not SAMPLER.active()
            SAMPLER.touch()
            if was_idle or SAMPLER.latest is None:
                SAMPLER.sample()  # the page just opened: do not hand it a 10-second-old sample
            with SAMPLER.lock:
                body = json.dumps(SAMPLER.latest).encode()
            self._send(200, body, "application/json")
            return
        if u.path == "/api/history":
            SAMPLER.touch()
            n = int((parse_qs(u.query).get("n") or [HISTORY_LEN])[0])
            with SAMPLER.lock:
                body = json.dumps(list(SAMPLER.history)[-n:]).encode()
            self._send(200, body, "application/json")
            return
        if u.path == "/health":
            self._send(200, b"ok", "text/plain")
            return
        self._send(404, b"not found", "text/plain")


def main() -> None:
    global SAMPLER
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=5175)
    a = ap.parse_args()
    SAMPLER = Sampler()
    time.sleep(0.3)
    SAMPLER.sample()
    threading.Thread(target=SAMPLER.run_forever, daemon=True).start()
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    srv.daemon_threads = True
    print(f"sysmon on http://{a.host}:{a.port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
