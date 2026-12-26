"""macOS 版的采样函数，接口和 sysmon/__init__.py 里读 /proc 的那些一样。用 psutil。"""

import os
import subprocess
import time

import psutil

from macos import plain_argv

CLK_TCK = os.sysconf("SC_CLK_TCK")
SKIP_NICS = ("lo", "bridge", "awdl", "llw", "utun", "anpi", "gif", "stf", "ap")


def cpu_times():
    rows = []
    for t in [psutil.cpu_times(), *psutil.cpu_times(percpu=True)]:
        rows.append((sum(t), t.idle))
    return rows


def memory():
    vm, sw = psutil.virtual_memory(), psutil.swap_memory()
    mb = 1024 * 1024
    return {"total": vm.total / mb, "used": (vm.total - vm.available) / mb, "cached": getattr(vm, "inactive", 0) / mb,
            "swap_total": sw.total / mb, "swap_used": sw.used / mb}


def traffic():
    down = up = 0
    for name, c in psutil.net_io_counters(pernic=True).items():
        if name.startswith(SKIP_NICS):
            continue
        down, up = down + c.bytes_recv, up + c.bytes_sent
    return down, up


def describe(pid):
    try:
        p = psutil.Process(pid)
        try:
            argv = plain_argv([a for a in p.cmdline() if a])
        except psutil.AccessDenied:
            argv = []
        if not argv:
            name = p.name()
            return name, f"[{name}]"
    except psutil.Error:
        return f"pid {pid}", ""
    program = os.path.basename(argv[0].split(" --")[0])
    label = program
    if program.startswith("python") and argv[1:2] == ["-m"] and len(argv) > 2:
        label = f"python -m {argv[2]}"
    elif program.startswith("python") or program in ("node", "bash", "sh"):
        script = next((a for a in argv[1:] if not a.startswith("-")), "")
        label = f"{program} {os.path.basename(script)}".strip()
    return label[:60], " ".join(argv)[:400]


def process_table():
    """pid → (用掉的 CPU 时间，按时钟滴答算, 内存字节, uid)"""
    table = {}
    for p in psutil.process_iter(["cpu_times", "memory_info", "uids"], ad_value=None):
        info = p.info
        if not info["cpu_times"] or not info["memory_info"] or not info["uids"]:
            continue
        t = info["cpu_times"]
        table[p.pid] = int((t.user + t.system) * CLK_TCK), info["memory_info"].rss, info["uids"].real
    return table


def cpu_model():
    try:
        return subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()
    except OSError:
        return ""


def uptime():
    return time.time() - psutil.boot_time()
