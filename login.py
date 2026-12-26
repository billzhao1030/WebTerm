"""从别的电脑进来时怎么登录，三选一：

  Password   自己的密码（默认）。第一次用时生成，只显示那一次，存的是散列。
  PortBoard  旁边有 ../portboard/ 就用它的统一登录，在那里登录一次，这台机器上的网站都认。
  Nobody     不登录。能连到这个端口的人都能用你的账号执行命令。

本机自己的连接（包括 SSH 转发）不走这里，见 server.py 的 guard。
"""
import asyncio
import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import socket
import ssl
import subprocess
import sys
import time
import weakref
from urllib.parse import quote

PASSWORD_MIN = 8
LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"  # 没有容易看错的 i l o 0 1


def addresses():
    """这台机器的 IPv4 地址，不算回环和虚拟网桥。"""
    if sys.platform == "darwin":  # macOS 没有 ip 命令
        import psutil
        skip = ("lo", "bridge", "awdl", "llw", "anpi", "gif", "stf", "ap")
        return [a.address for name, addrs in psutil.net_if_addrs().items() if not name.startswith(skip)
                for a in addrs if a.family == socket.AF_INET]
    out = subprocess.run(["ip", "-4", "-o", "addr", "show", "up"], capture_output=True, text=True).stdout
    rows = (line.split() for line in out.splitlines())
    return [row[3].split("/")[0] for row in rows if not row[1].startswith(("lo", "docker", "br-", "veth", "virbr"))]


def own_tailnet():
    """你自己用用户态跑的 tailscaled 的地址。它没有网卡，addresses() 看不到；从那边来的都像本机连进来的，不用密码。"""
    found = []
    running = subprocess.run(["ps", "-xww", "-o", "args="], capture_output=True, text=True).stdout
    for line in running.splitlines():
        program, _, rest = line.partition(" ")
        if program.rpartition("/")[2] != "tailscaled" or "userspace-networking" not in rest:
            continue
        where = re.search(r"-socket[= ](\S+)", rest)
        with contextlib.suppress(OSError, subprocess.TimeoutExpired):  # 没装 tailscale 命令，或者它没反应
            out = subprocess.run(["tailscale", *([f"--socket={where[1]}"] if where else []), "ip", "-4"], capture_output=True, text=True, timeout=3).stdout
            found += out.split()
    return found


class Password:
    COOKIE, AGE = "__Host-webterm", 90 * 86400  # __Host-：只在加密连接里传，也不会给别的域名
    tailnet = True  # 系统自带的 Tailscale（100.x）也能进，反正都要密码
    page = "/login"

    def __init__(self, state_dir):
        self.file, self.cert, self.key = (state_dir / name for name in ("login.json", "cert.pem", "key.pem"))
        self.turns = weakref.WeakValueDictionary()  # 从哪来 → 锁：一个地址一次只能试一个
        self.waiting = 0

    def _load(self):
        return json.loads(self.file.read_text())  # 每次现读，换了密码马上生效

    def ensure(self):
        """还没有密码就生成一个并返回它，否则 None。"""
        if self.file.exists():
            return None
        password = "-".join("".join(secrets.choice(LETTERS) for _ in range(4)) for _ in range(4))
        self.set(password)
        return password

    def set(self, password):
        """换密码连签名的钥匙一起换，所有登录过的设备都要重新登录。"""
        salt = secrets.token_bytes(16)
        tmp = self.file.with_suffix(f".{os.getpid()}.tmp")
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump({"salt": salt.hex(), "hash": self._hash(password, salt), "key": secrets.token_hex(32)}, f)
        tmp.replace(self.file)

    @staticmethod
    def _hash(password, salt):
        return hashlib.scrypt(password.encode("utf-8", "surrogatepass"), salt=salt, n=2 ** 14, r=8, p=1).hex()

    def matches(self, password):
        saved = self._load()
        return hmac.compare_digest(self._hash(password, bytes.fromhex(saved["salt"])), saved["hash"])

    async def attempt(self, password, who):
        """对了返回凭证，错了等一秒再返回 ""；排队的太多就 None。"""
        if self.waiting >= 20:
            return None
        turn = self.turns.setdefault(who, asyncio.Lock())
        self.waiting += 1
        try:
            async with turn:
                if await asyncio.to_thread(self.matches, password):
                    return self.issue()
                await asyncio.sleep(1)
                return ""
        finally:
            self.waiting -= 1

    def issue(self):
        """一张新的登录凭证。换了密码以后，换密码的那台设备拿它接着用，不用重新登录。"""
        expires = str(int(time.time()) + self.AGE)
        return f"{expires}.{self._sign(expires)}"

    def _sign(self, expires):
        return hmac.new(bytes.fromhex(self._load()["key"]), expires.encode(), hashlib.sha256).hexdigest()

    def valid(self, cookies):
        expires, _, mark = cookies.get(self.COOKIE, "").partition(".")
        return expires.isascii() and expires.isdigit() and int(expires) > time.time() and hmac.compare_digest(mark.encode(), self._sign(expires).encode())

    def ssl_context(self):
        """自签证书，浏览器第一次会警告，放行一次就好。825 天是苹果设备能接受的上限。"""
        if not (self.cert.exists() and self.key.exists()):
            names = [f"DNS:{socket.gethostname()}", *(f"IP:{address}" for address in addresses())]
            os.close(os.open(self.key, os.O_WRONLY | os.O_CREAT, 0o600))
            subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-days", "825", "-subj", "/CN=WebTerm",
                            "-addext", "subjectAltName=" + ",".join(names), "-addext", "extendedKeyUsage=serverAuth", "-keyout", self.key, "-out", self.cert],
                           check=True, capture_output=True)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.cert, self.key)
        return context


class Nobody(Password):
    page = None

    def ensure(self):
        return None

    def valid(self, cookies):
        return True


class PortBoard:
    tailnet = False  # 用它的这台机器上，网卡里的 100.x 是别人的 tailnet，那边不给进

    def __init__(self, sso):
        self.sso, self.ssl_context = sso, sso.ssl_context

    def ensure(self):
        self.sso.ensure()

    def valid(self, cookies):
        return self.sso.valid(cookies.get(self.sso.HTTPS_COOKIE, ""), self.sso.load()["https_key"])

    def where(self, host, name):
        return f"https://{name}:{self.sso.load()['login_port']}/login?next={quote(f'https://{host}/', safe='')}"
