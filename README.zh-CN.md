<p align="center"><img src="static/icon.svg" width="88" alt=""></p>
<h1 align="center">WebTerm</h1>

<p align="center">
  <strong>在任何浏览器或桌面 App 里，用你那台 Linux 或 Mac 的终端。</strong><br>
  每条命令是一张卡片，关掉窗口，终端照样在跑。<br>
  合上电脑，拿起手机，接着干。
</p>

<p align="center">
  <a href="https://github.com/billzhao1030/WebTerm/releases/latest"><img src="https://img.shields.io/github/v/release/billzhao1030/WebTerm?color=0969da&label=release" alt="最新版本"></a>
  <a href="https://github.com/billzhao1030/WebTerm/actions/workflows/build.yml"><img src="https://github.com/billzhao1030/WebTerm/actions/workflows/build.yml/badge.svg?branch=main" alt="自动测试"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-3b3978" alt="Python 3.11 以上">
  <img src="https://img.shields.io/badge/build%20step-none-2d6a4f" alt="没有构建步骤">
  <img src="https://img.shields.io/badge/server-Linux%20%7C%20Mac-5b3a8c" alt="服务器能装在 Linux 和 Mac 上">
  <img src="https://img.shields.io/badge/app-Mac%20%7C%20Windows%20%7C%20Linux-1f4e79" alt="Mac、Windows、Linux 都有 App">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-444" alt="MIT 许可证"></a>
</p>

<p align="center">
  <a href="#快速开始">快速开始</a> ·
  <a href="https://github.com/billzhao1030/WebTerm/releases/latest">下载 App</a> ·
  <a href="docs/guide.zh-CN.md">使用手册</a> ·
  <a href="README.md">English</a>
</p>

<p align="center">
  <img src="docs/images/main.zh-CN.png" width="960" alt="两个终端并排，每条命令一张卡片，左边是侧栏，右边是目录树">
</p>

---

## 为什么做它

你有一台很强的 Linux，人却常常坐在另一台电脑前。用 SSH 能连上，可是笔记本一合就断，输出混成长长的一片，传个文件、看眼显卡又要换别的工具。
WebTerm 把这些放进了一个网页。

| 远程干活时 | 用 WebTerm |
|---|---|
| 电脑合盖、网络断了 | 程序照样跑，页面自己重连。 |
| 哪条命令失败了？它的输出从哪开始？ | 一条命令一张卡片，红点绿点、耗时、复制按钮都在上面。 |
| 跑很久的命令结束了，你不在旁边 | 会提醒你。Claude Code、Codex 停下来等你时也会。 |
| 想看个文件、改一行、传点东西 | 终端旁边就是目录树，点开就看，当场就改，拖进来就传。 |
| 命令要先打个草稿，想法要随手记下来 | 终端旁边开一块白板，写好了一键填进命令行。 |
| 显卡还在跑吗？ | 侧栏上就有数字，点一下是完整的监控。 |
| 从台式机换到笔记本、手机 | 还是那些终端，还是那个布局。 |
| 机器重启了 | 终端自己回来，名字、文件夹、以前的输出都在。 |

## 长什么样

<table>
  <tr>
    <td width="50%" align="center"><strong>一边干活，一边看着机器</strong></td>
    <td width="50%" align="center"><strong>不离开网页就能改文件</strong></td>
  </tr>
  <tr>
    <td><img src="docs/images/monitor.zh-CN.png" alt="终端旁边开着系统监控，有 CPU、内存、显卡、显存、每个核心和网络"></td>
    <td><img src="docs/images/edit.zh-CN.png" alt="正在编辑一个 Python 文件，右边是目录树"></td>
  </tr>
</table>

<p align="center"><strong>先在白板上写好，再填进终端</strong></p>
<p align="center"><img src="docs/images/notes.zh-CN.png" width="860" alt="终端旁边开着白板，左边是分了文件夹的列表，右边是正在写的一条"></p>

<p align="center"><strong>你自己的 tmux 会话，换个样子，还有小动物陪你打字</strong></p>
<p align="center"><img src="docs/images/tmux.zh-CN.png" width="860" alt="分成三格的 tmux 会话，用的是 Bubu 和 Dudu 的样子，最上面一栏和底下的状态栏上有小熊和熊猫"></p>

<table>
  <tr>
    <td width="74%" align="center"><strong>六种主题，按 Alt+K 调出常用命令</strong></td>
    <td width="26%" align="center"><strong>手机上</strong></td>
  </tr>
  <tr>
    <td><img src="docs/images/dark.zh-CN.png" alt="深色主题，常用命令的菜单打开着"></td>
    <td align="center"><img src="docs/images/phone.zh-CN.png" width="230" alt="手机上一次看一个终端"></td>
  </tr>
</table>

<sub>图里的终端跑在演示文件夹里，机器负载是示例数据。</sub>

## 有什么

**终端**

- **就是真的 bash。** 你的别名、函数、历史都在，vim、htop、ssh、Claude Code 照常用。
- **分屏、标签、浮动窗口。** 拖到哪边就停在哪边。能起名字、能排顺序，换台设备也找得到。
- **你自己的 tmux 会话也在。** 它们列在侧栏里，可以接上、改名，也可以不管。
- **用 tmux 不用按前缀键。** 加一格、关一格、排均匀，点一下或者按一个快捷键就行，格子之间的边也能直接拖。
- **搜索**一个终端的输出，折叠起来的也找得到。

**文件**

- **目录树跟着你的 `cd` 走**，能看、能改、能上传下载、能新建文件夹，删错了能撤销。
- **改得放心。** 编码和权限不变，别处改过的文件不会被悄悄盖掉。

**白板**

- **随手记，不怕丢。** 可以有很多条，边写边存，能搜索、置顶、分文件夹，删掉的留 30 天，所有设备共用。
- **一键填进终端。** 光标所在的那一行，或者选中的几行。回车才运行。

**心里有数**

- **提醒**：长命令跑完、AI 助手在等你、内存或磁盘快满、显卡忙了很久又停下来。
- **系统监控**：CPU、内存、显卡、显存、网络最近十分钟的曲线，还有最占资源的进程。

**合你的习惯**

- **六种主题，中英文字体分开选，快捷键全都能改。** 中文默认是楷体。
- **tmux 状态栏有九种样子**，也能自己配，可以只换那一条，也可以换整个网页。
- **Bubu 和 Dudu**，一只小熊一只熊猫。程序在输出它们就跑，安静了就睡觉，你打字它也敲键盘。默认不出来，在「设置 → tmux」里选。
- **界面有中文和英文。**
- **很轻。** 没开网页时，服务器只占一个 CPU 核心的 0.15% 左右、44 MB 内存（在一台 32 线程的台式机上实测）。

## 快速开始

装在你想远程用的那台电脑上。

**Linux。** 要有 `tmux` 和 Python 3.11 以上，不用 root。

```bash
git clone https://github.com/billzhao1030/WebTerm.git
cd WebTerm
python3 -m pip install aiohttp
./autostart.sh on --lan
```

**Mac。** 要先装 [Homebrew](https://brew.sh)。系统自带的 bash 太老，WebTerm 用 Homebrew 装的那个。

```bash
brew install tmux bash python
git clone https://github.com/billzhao1030/WebTerm.git
cd WebTerm
python3 -m venv .venv
.venv/bin/pip install aiohttp psutil
./autostart.sh on --lan
```

它马上启动，以后重启电脑也会自己起来，并告诉你去哪里打开：

```
WebTerm 的地址：
  http://127.0.0.1:8822/   （这台机器自己）
  https://192.168.1.20:8822/
  https://100.101.102.103:8822/   (Tailscale)

密码：xxxx-xxxx-xxxx-xxxx
```

**在别的电脑上打开其中一个地址，输一次密码，就进去了。** 机器的 IP 和 Tailscale 的 IP 都行。
证书是自己签的，浏览器第一次会警告，选择继续就好。

| 你想 | 运行 |
|---|---|
| 只在这台机器上试试 | `python3 server.py` |
| 换成自己的密码 | 网页里“设置 → 访问”，或者 `python3 server.py --password` |
| 网络里的人你都信得过，不要密码 | `./autostart.sh on --lan --login none` |
| 不开放到网络上，只从 SSH 进来 | `./autostart.sh on`，再在自己电脑上跑 `ssh -N -L 8822:127.0.0.1:8822 你@服务器` |
| 卸掉服务 | `./autostart.sh off` |

在 Mac 上，表里的 `python3` 换成 `.venv/bin/python`。Mac 睡着了就连不上，要[让它别睡](docs/guide.zh-CN.md#装在-mac-上)。

> [!WARNING]
> 能进来的人，就能用你的账号执行任何命令。别把 WebTerm 放到公网上；`--login none` 只用在每台设备你都信得过的网络里。

手册里写了[每一种进来的办法](docs/guide.zh-CN.md#从别的电脑进来)和[谁能进来](docs/guide.zh-CN.md#谁能进来)。

## 装 App

用浏览器就够了。App 多了这些：浏览器占着的快捷键（⌘T、⌘W）、Mac 上的 SF Mono、http 地址也能弹的桌面通知。第一次打开填一次服务器地址。

| 系统 | 到 [Releases](https://github.com/billzhao1030/WebTerm/releases/latest) 下载 |
|---|---|
| Mac | M 系列用 `mac-arm64.dmg`，Intel 用 `mac-x64.dmg` |
| Windows | `win-x64.exe`，ARM 电脑用 `win-arm64.exe` |
| Ubuntu、Debian | `linux-amd64.deb` |
| 别的 Linux | `linux-x86_64.AppImage` |
| 手机、平板 | 用浏览器打开，添加到主屏幕 |

App 没有签名，Mac 和 Windows 第一次打开会拦一下，[这样打开](docs/guide.zh-CN.md#桌面-app)。

## 怎么做到的

```
输入框 → server.py → bash（shell.bash 在提示符和命令前后埋下看不见的记号）
                      ├→ 屏幕：xterm.js 画，全屏程序用
                      └→ 录像：cards.js 按记号切成卡片
```

- **程序靠一份私有的 tmux 活着**，重启网页服务不会断，和你自己的 tmux 互不相干。
- **服务端是普通的 Python，只依赖 `aiohttp`，Mac 上多一个 `psutil`。** 网页是普通的 JavaScript，不用打包，不用编译。
- **东西都留在你的机器上。** 没有账号，没有云服务，不收集任何数据。

```
.
├── server.py          网页服务、终端、文件、谁能进来
├── recorder.py        录下输出，刷新后卡片还在
├── login.py           密码和证书
├── revive.py          重启后把终端开回来
├── splits.py          算 tmux 的格子怎么分匀
├── shell.bash         提示符和命令前后的记号
├── sysmon/            系统监控
├── macos.py、mac/     Mac 上不一样的地方，和它的启动脚本
├── static/            网页：卡片、文件、设置、主题
├── app/               桌面 App（Electron）
└── tests/             服务端、浏览器、App 的测试
```

## 现在的状态

WebTerm 还很新，在一台 Ubuntu 上开发，也在上面用着，Mac 版的服务器是新加的。每次推送都会在 GitHub 上测试：服务器在 Linux 和 Mac 上测，App 在 Mac、Windows、Linux 上打包并启动一遍。
Safari、Firefox、真的手机和真的中文输入法还没有人手动试过，[遇到问题欢迎告诉我](https://github.com/billzhao1030/WebTerm/issues)。

想自己跑测试或打包 App，看[开发](docs/guide.zh-CN.md#开发)。

## 引用

如果 WebTerm 对你的工作有帮助，可以这样引用：

```bibtex
@software{zhao_webterm_2026,
  author  = {Zhao, Xunyi},
  title   = {{WebTerm}: Terminals of a Linux Machine in the Browser or a Desktop App},
  year    = {2026},
  version = {1.5.0},
  url     = {https://github.com/billzhao1030/WebTerm}
}
```

## 许可证

[MIT](LICENSE)。WebTerm 用到了 [xterm.js](https://xtermjs.org)、[dockview](https://dockview.dev) 和 [tmux](https://github.com/tmux/tmux)。
`static/vendor/` 里的文件各按各的许可证：xterm.js 和 dockview 是 MIT，JetBrains Mono、Fira Code、霞鹜文楷、Maple Mono 这几款字体是 SIL OFL 1.1。
