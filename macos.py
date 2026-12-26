"""macOS 上代替 Linux 专有东西的小工具：/proc、inotify、setsid --ctty、boot_id。只在 sys.platform == "darwin" 时用。"""

import ctypes
import errno
import fcntl
import os
import select
import shutil
import socket
import struct
import termios

import psutil


def extra_attributes(path):
    """Python 在 macOS 上没有 os.listxattr。com.apple.provenance 是系统给每个新文件都贴的，不算。ACL 不在里面，另外看。"""
    libc = ctypes.CDLL(None, use_errno=True)
    libc.listxattr.restype = ctypes.c_ssize_t
    names = ctypes.create_string_buffer(65536)  # XATTR_MAXNAMELEN 才 127，够放几百个
    size = libc.listxattr(os.fsencode(path), names, ctypes.c_size_t(len(names)), 0)
    if size < 0:
        raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()))
    found = [name for name in names.raw[:size].split(b"\0") if name and name != b"com.apple.provenance"]
    libc.acl_get_file.restype = ctypes.c_void_p
    if acl := libc.acl_get_file(os.fsencode(path), 0x100):  # ACL_TYPE_EXTENDED
        libc.acl_free(ctypes.c_void_p(acl))
        found.append(b"acl")
    return found


def ctty():
    """给 preexec_fn 用：新开一个会话，把 stdin（PTY 的 slave）设成控制终端。相当于 setsid --ctty。"""
    os.setsid()
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)


FRAMEWORK_PYTHON = "/Python.app/Contents/MacOS/Python"


def plain_argv(argv):
    """系统自带的 python3 和 Homebrew 的，都会换成 Python.app 里的那个程序再跑，argv[0] 就成了它。改回 python3，
    不然 python3 train.py 会被叫成 Python，而不是 train.py。"""
    if argv and argv[0].endswith(FRAMEWORK_PYTHON):
        return ["python3", *argv[1:]]
    return argv


def read_argv(pid):
    """进程的命令行；拿不到就抛 OSError，和读 /proc/<pid>/cmdline 一样。"""
    try:
        return plain_argv([a for a in psutil.Process(pid).cmdline() if a])
    except psutil.Error as e:
        raise OSError(str(e)) from None


def terminal_group(pid):
    """进程所在终端的前台进程组（/proc/<pid>/stat 里的 tpgid）。"""
    info = ctypes.create_string_buffer(136)  # struct proc_bsdinfo
    if ctypes.CDLL(None).proc_pidinfo(pid, 3, ctypes.c_uint64(0), info, len(info)) != len(info):  # 3 是 PROC_PIDTBSDINFO
        raise ProcessLookupError(pid)
    return struct.unpack_from("=I", info, 112)[0]  # e_tpgid


def tcp_table():
    """系统里所有的 TCP 连接，netstat 也是读这个。相当于 /proc/net/tcp。"""
    libc = ctypes.CDLL(None, use_errno=True)
    size = ctypes.c_size_t()
    while True:
        libc.sysctlbyname(b"net.inet.tcp.pcblist_n", None, ctypes.byref(size), None, ctypes.c_size_t(0))
        table = ctypes.create_string_buffer(size.value)
        if libc.sysctlbyname(b"net.inet.tcp.pcblist_n", table, ctypes.byref(size), None, ctypes.c_size_t(0)) == 0:
            return table.raw[:size.value]
        if ctypes.get_errno() != errno.ENOMEM:  # ENOMEM：两次之间连接变多了，再来一次
            raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()))


def tcp_owner(table, client, server):
    """在 tcp_table() 里找 client→server 这条连接，返回客户端 socket 的 uid，没有就 None。

    表头后面，每条连接是连着的几块，每块开头是长度和种类，按 8 字节对齐。
    0x10 是地址（xnu 的 xinpcb_n），紧跟着的 0x01 是 socket（xsocket_n），里面有 uid。
    """
    wanted = struct.pack(">HH", server[1], client[1]), socket.inet_aton(server[0]), socket.inet_aton(client[0])
    at, found = struct.unpack_from("=I", table)[0], False
    while at + 8 <= len(table):
        size, kind = struct.unpack_from("=II", table, at)
        if size < 8:
            return None
        if kind == 0x10 and size >= 80:
            found = (table[at + 16:at + 20], table[at + 60:at + 64], table[at + 76:at + 80]) == wanted
        elif kind == 0x01 and found:
            return struct.unpack_from("=I", table, at + 64)[0]
        at += (size + 7) & ~7
    return None


class LogWatch:
    """盯着一个录像文件夹：里面有动静，fd 就可读。kqueue 盯文件夹只知道多了、少了文件，所以正在写的那一段要另外盯。"""

    def __init__(self, directory):
        self.queue = select.kqueue()
        self.fd = self.queue.fileno()
        self.path = self.file = None
        try:
            self.directory = self._add(directory)
        except OSError:
            self.queue.close()
            raise

    def _add(self, path):
        fd = os.open(path, os.O_EVTONLY | os.O_CLOEXEC)
        self.queue.control([select.kevent(fd, select.KQ_FILTER_VNODE, select.KQ_EV_ADD | select.KQ_EV_CLEAR, select.KQ_NOTE_WRITE | select.KQ_NOTE_EXTEND)], 0)
        return fd

    def follow(self, path):
        """接下来要读这一段。还没有这个文件就先不盯，它一出现文件夹那边会有动静。"""
        if path == self.path:
            return
        if self.file is not None:
            os.close(self.file)  # 关掉就不盯了
        self.path = self.file = None
        try:
            self.file = self._add(path)
        except FileNotFoundError:
            return
        self.path = path

    def drain(self):
        self.queue.control(None, 16, 0)

    def close(self):
        for fd in (self.file, self.directory):
            if fd is not None:
                os.close(fd)
        self.queue.close()


def boot_id():
    return str(int(psutil.boot_time()))


def bash():
    """系统自带的 bash 3.2 太老（shell.bash 要 5.x），优先用 Homebrew 的。"""
    for path in ("/opt/homebrew/bin/bash", "/usr/local/bin/bash"):
        if os.access(path, os.X_OK):
            return path
    return shutil.which("bash") or "bash"
