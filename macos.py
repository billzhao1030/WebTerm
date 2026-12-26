"""macOS 上代替 Linux 专有东西的小工具：/proc、setsid --ctty、boot_id。只在 sys.platform == "darwin" 时用。"""

import fcntl
import os
import shutil
import subprocess
import termios

import psutil


def ctty():
    """给 preexec_fn 用：新开一个会话，把 stdin（PTY 的 slave）设成控制终端。相当于 setsid --ctty。"""
    os.setsid()
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)


def read_argv(pid):
    """进程的命令行；拿不到就抛 OSError，和读 /proc/<pid>/cmdline 一样。"""
    try:
        return [a for a in psutil.Process(pid).cmdline() if a]
    except psutil.Error as e:
        raise OSError(str(e)) from None


def terminal_group(pid):
    """进程所在终端的前台进程组（/proc/<pid>/stat 里的 tpgid）。"""
    out = subprocess.run(["ps", "-o", "tpgid=", "-p", str(pid)], capture_output=True, text=True).stdout
    return int(out.strip())  # 进程没了就是空的，抛 ValueError


def boot_id():
    return str(int(psutil.boot_time()))


def bash():
    """系统自带的 bash 3.2 太老（shell.bash 要 5.x），优先用 Homebrew 的。"""
    for path in ("/opt/homebrew/bin/bash", "/usr/local/bin/bash"):
        if os.access(path, os.X_OK):
            return path
    return shutil.which("bash") or "bash"
