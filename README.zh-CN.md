# WebTerm

[English](README.md) | 简体中文

浏览器里的终端，也有 Mac、Windows、Linux 的桌面 App。终端跑在一台 Linux 电脑上，你从别的电脑打开，关掉窗口它也一直在。

![WebTerm](docs/screenshot.zh-CN.png)

- 每条命令是一张卡片：成功还是失败、跑了多久一眼看到，输出能折叠、能复制。
- 开很多个，拖着分屏，每个都能起名字。换一台设备打开还是原来的布局。
- 右边能打开一棵目录树，跟着你的 `cd` 走，点文件就能看内容。把文件拖进网页就能上传。
- 长命令跑完了，或者 Claude Code、Codex 停下来等你，会提醒你。
- 占满屏幕的程序（vim、htop、Claude Code）照常用。
- 字体、字号、粗细、配色、快捷键都能改，中文默认楷体。
- 界面有中文和英文，默认跟随浏览器，在「设置 → 外观 → 语言」里换。

## 装服务器

装在你想远程用的那台 Linux 上。要有 tmux 和 Python 3.11 以上，不用 root，没有构建步骤。

```bash
git clone https://github.com/billzhao1030/WebTerm.git && cd WebTerm
python3 -m pip install aiohttp
python3 server.py       # 先试试：http://127.0.0.1:8822/
./autostart.sh on       # 满意了就装成开机自启的服务；off 关掉，status 看状态
```

## 从别的电脑进来

能打开这个页面就等于能用你的账号执行任何命令，所以默认只有这台机器自己能连。从外面进来有三条路：

| | 怎么做 | 打开 |
|---|---|---|
| **SSH**（最省事） | 在自己电脑上 `ssh -N -L 8822:127.0.0.1:8822 你@服务器` | `http://127.0.0.1:8822/` |
| **Tailscale** | tailscaled 以你自己的账号、用户态方式跑（`--tun=userspace-networking`） | `http://服务器的 100.x 地址:8822/` |
| **局域网** | `./autostart.sh on --lan`，要有 Port Board 管登录，见下 | `https://服务器 IP:8822/` |

系统自带的那种 Tailscale（root 跑的）不行：流量不从本用户的回环进来，会被挡掉，请走 SSH。

`--lan` 的登录和证书由另一个项目 Port Board 提供，要放在旁边的 `../portboard/`，它还没有公开。
没登录会跳到 `https://<IP>:8866/login`，登录完自动回来。证书是自己签的，浏览器第一次会警告。

## 装 App

到 [Releases](https://github.com/billzhao1030/WebTerm/releases/latest) 下载：

| 系统 | 文件 | 第一次打开 |
|---|---|---|
| Mac（M 系列） | `mac-arm64.dmg` | 系统会拦，因为没有花钱买苹果的签名。先打开一次，再到「系统设置 → 隐私与安全性」最下面点「仍要打开」 |
| Mac（Intel） | `mac-x64.dmg` | 同上 |
| Windows | `win-x64.exe`（ARM 电脑用 `win-arm64.exe`） | 弹出蓝色窗口时点「更多信息 → 仍要运行」 |
| Ubuntu、Debian | `linux-amd64.deb` | `sudo apt install ./WebTerm-*.deb` |
| 别的 Linux | `linux-x86_64.AppImage` | 加上可执行权限，双击 |

第一次打开会问地址，填服务器的 IP 就行，之后直接进去。App 只是一个窗口，终端都在服务器上。和浏览器比，它多了：

- 浏览器占着的键都能用。Mac 上默认就是 ⌘T 新建、⌘W 关闭、⌘D 分屏、⌘1–9 切换。
- Mac 上直接用系统「终端」里的 SF Mono，不用另外装。
- 自签证书信任一次就不再问；证书要是被人换了，会拦下来告诉你。
- 服务器地址是 http 时也能弹桌面通知。

手机和平板没有安装包，用浏览器打开后「添加到主屏幕」。手机上一次看一个终端：左上角的按钮打开侧栏，底下有一排手机键盘上没有的键（Esc、Tab、Ctrl、方向键）。

## 页面怎么用

- **输入框**：回车运行，Shift+Enter 换行，↑ ↓ 翻历史（先打几个字就只翻以它开头的），Tab 补全命令和文件名，
  Ctrl+L 清屏。中文输入法正常用。
- **卡片**：绿点成功，红点失败（写着退出码），灰点是你自己停的。右边是耗时。鼠标移上去有「复制输出」和「再来一次」。
  超过 40 行会折起来，点一下展开；每条命令最多留 5000 行，每个终端最多留 200 张卡片。
- **命令在跑的时候**，按键直接发给它（输密码、答 y/n、Ctrl+C），输出实时进卡片。
- **占满屏幕的程序**（Claude Code、nano、less、htop、ssh）会自动切成传统终端的画面，退出就回到卡片。
  判断错了的话，右下角「原样显示」可以手动切。
- **侧栏**：列出全部终端，绿点表示有程序在跑，变淡的是没打开、在后台的，点一下就打开。你自己用命令行开的 tmux 会话在最下面，
  能接上，关标签不会结束它们。上下拖能换顺序，所有设备看到的一样，Alt+1–9 也跟着这个顺序。侧栏能收成一条窄边，边缘能拖着调宽窄。
- **文件**：左下角「文件」或者 Alt+E（Mac 的 App 里是 ⌘E）打开右边的目录树。它显示当前终端所在的文件夹，换终端、`cd` 都会跟着走，新建的文件会自己出现。
  名字以点开头的排在后面，点右上角的眼睛可以不显示。
  点文件夹展开，点文件看内容（文字和图片，只看不改）。每个文件夹标着里面有几项，双箭头按钮让整棵树再展开一层，看清整体结构；上面的路径能点，往外走。
  鼠标移上去有「进入」（在终端里 `cd` 过去）和「填入」（把路径填进输入框；正在跑 Claude Code 之类的程序时，直接交给它）。
- **新建文件夹和删除**：在文件栏里右键一个文件或文件夹，或者点它的 ⋯。文件栏上面的按钮在终端所在的文件夹里新建。删除（Delete 键也行）是移到系统的回收站（`~/.local/share/Trash`），几秒内能点「撤销」。回收站不会自动清空，里面的东西还占着空间。
- **改名**：双击名字（侧栏或标签上），或者按 F2。改的就是 tmux 会话的真名，正在跑的程序不受影响；反过来用 `tmux rename-session` 改，网页也会跟着变。
  `.` `:` `$` 和反斜杠 tmux 用不了，会换成下划线，也不能重名。没起名字的终端显示所在的目录名，清空就回到那样。
- **tmux 会话**：在侧栏的名字上点右键，或者点 ⋯，可以接上（attach）、断开（detach）、改名、删除，还能复制 attach 命令拿去别的终端里用。删除之前会先问。
- **关闭就是结束**，几秒内可以点「撤销」。里面还有程序在跑时会问：结束它，还是留在后台。
- **并排**：把标签（或者侧栏里的终端）拖到另一个终端的左、右、上、下边缘再松手，就停在那一边；拖到中间合成一组；按住 **Shift** 拖变成浮动窗口。
  中间的分隔线能拖着调大小。「排列」菜单一键左右并排、上下并排、铺成网格、合成一组。
  每组右上角的两个小图标直接在右边、下面新开一个。
- **搜索**：点终端右上角的放大镜，或者按 Ctrl+Shift+F（Mac 的 App 里是 ⌘F）。从最新的往上找，回车找更早的，Shift+回车找更新的。卡片里折叠起来的输出也找得到；你自己的 tmux 会话用 tmux 自带的搜索，历史都找得到。
  Claude Code 这种占满整屏的程序，历史在它自己手里，只能找到眼前这一屏。
- **上传**：把文件拖到终端上，就传到它当前的目录，路径会替你填好；拖到文件栏的某个文件夹上，就传进那个文件夹。不想拖就点文件栏上的上传按钮。从不覆盖已有的文件，重名的 `a.txt` 会变成 `a (1).txt`。文件夹要先打包成一个文件。
- **提醒**：跑了 10 秒以上的命令结束了，或者 Claude Code、Codex 停下来等你，侧栏上它的名字会标一个橙点，网页标题上写着有几个。人不在这个网页上时还会弹桌面通知，要先在「设置 → 终端」里允许；浏览器只让 https 或本机地址弹。在那个终端里按过键，所有设备上的提醒就都收回。
- 布局存在服务器上，换一台设备打开还是原来的样子。只有正在用的那个页面会保存布局。

## 设置

左下角「设置」，改了马上生效，每台设备各存各的。

- **外观**：语言（跟随浏览器、简体中文、English）、主题（六种，含跟随系统）、强调色、疏密、圆角。
- **字体**：英文和中文分开选，也能自己填这台设备上装了的字体名；字号、粗细、行距、连字。
- **终端**：新终端开在哪、多少行折叠、撤销留几秒、提醒、隐藏文件、光标。
- **快捷键**：点一下再按新的组合就改好了，撞了会从原来那个动作拿走。
- **App**：下载桌面 App；在 App 里是换一台电脑。

SF Mono 是苹果的，不能随网页发。Mac 的 App 和 Safari 直接能用；别的浏览器要先把它装进系统，见 https://developer.apple.com/fonts/ ，没有时用 JetBrains Mono。

想加东西：主题、字体、快捷键、设置项都是 `static/prefs.js` 里的表，添一行，设置窗口里就多一项。卡片的样子在 `static/style.css`。刷新页面即可，不用重启。

## 复制粘贴

卡片里直接选字，Ctrl+C / Cmd+C 复制；输入框里照常粘贴，多行也行。
全屏程序的画面里是这样：

| | Mac | Windows / Linux |
|---|---|---|
| 复制 | 直接拖选，松手就复制好了 | 直接拖选，松手就复制好了 |
| 程序自己占了鼠标时 | 按住 Option 拖选，再 Cmd+C | 按住 Shift 拖选，再 Ctrl+C |
| 粘贴 | Cmd+V | Ctrl+V 或 Ctrl+Shift+V |
| Claude Code 里换行 | Shift+Enter | Shift+Enter |

Ctrl+W、Ctrl+T、Ctrl+N 是浏览器自己的快捷键，网页拦不住（App 里没这个问题）。误关了页面也没事，重新打开就接着用。

## 什么会断，什么不会

| 发生了什么 | 终端 | 页面 |
|---|---|---|
| 关浏览器、电脑合盖、断网、重启 WebTerm 服务 | 还在 | 自动重连，或重新打开就回来，卡片也在 |
| 点标签上的 ×，或者 `exit` | 结束 | 标签关掉 |
| 这台机器重启 | **没了** | 布局还在，点「重新打开」会回到原来的目录 |

断线期间敲的字不会发出去，也不会攒着，免得重连后突然执行。

## 怎么做到的

```
输入框 → server.py → bash（shell.bash 在提示符和命令前后埋下看不见的记号）
                      ├→ 屏幕：xterm.js 画，全屏程序用
                      └→ 录像：recorder.py 存成分段文件 → cards.js 按记号切成卡片
```

- 让程序一直活着靠的是一份私有的 tmux（`tmux -L webterm`，配置在 `engine.conf`），和你自己的 tmux 互不相干。
  没有自己重写这一层：重启网页服务时程序不能断，这件事它已经做得很稳。
- 录像在 `state/log/`，只有本用户能读，每个终端最多约 6 MB，终端结束后删掉。里面有你命令的全部输出。
- 命令会马上写进 `~/.bash_history`，所有终端的 ↑ 都能翻到。空格开头的不记。

## 谁能进来

每个请求（包括静态文件）都要过三关：

1. **看从哪个地址进来的。** 局域网地址要登录。系统网卡上的 100.x（root 跑的 Tailscale）直接断开，那可能是别人的 tailnet。
   127.0.0.1 不用密码，但只认本用户的连接：机器上可能还有别的账号，光绑回环挡不住他们。
   服务从 `/proc/net/tcp` 查出连接另一头属于哪个 uid，不是自己的就拒绝。
   SSH 转发和用户态的 tailscaled 都跑在这个账号下，所以能过。
2. **Host 头**只能是 IP、`localhost`、不带点的机器名或 `*.ts.net`，防 DNS rebinding。
3. **WebSocket 和所有会改东西的请求**，Origin 必须和 Host 一致，防别的网页偷偷连过来。

从自己 tailnet 进来没有密码，里面的设备都能进，所以别把这台机器分享给别人的 tailnet，也别对它开 Funnel。

**别把 8822 加进反向代理，也别用 `ssh -R` 转发出去。** 用自己账号跑的代理在第 1 关看来就是本人。

## 开机自启

`./autostart.sh on` 写一个 `~/.config/systemd/user/webterm.service` 并启动。想换参数就重新跑一次，比如 `./autostart.sh on --port 9000`。
日志在 `logs/webterm.log`。unit 里有两处讲究：

- **`KillMode=process`**：如果 tmux server 是网页服务拉起来的，它就在服务的 cgroup 里，
  默认设置会在重启服务时把所有会话一起杀掉。
- **PATH 抄的是你跑脚本时的**，这样会话里的 `python3` 和你平时用的是同一个。

## 测试

```bash
python3 tests/test_server.py    # 服务端，约 20 秒
python3 tests/e2e.py            # 用无头 Chrome 走一遍页面，十组并行，约 30 秒（要 pip install websocket-client）
cd app && npm ci && npm test    # 桌面 App，没有屏幕的机器上用 node test/app.js --headless
```

都用临时的 HOME、状态目录和私有 tmux，不碰正在用的终端和命令历史。手动试的时候也请这样隔离：

```bash
HOME=/tmp/webterm-try python3 server.py --port 8899 --tmux-socket try --outside-socket try-out --state-dir /tmp/webterm-try
tmux -L try kill-server         # 用完收掉
```

## 打包 App

App 在 `app/`，是一个 Electron 外壳。推一个 `v` 开头的 tag，GitHub Actions 就在三种系统上打包、启动测试，再发到 Releases：

```bash
cd app && npm version 1.0.1 --no-git-tag-version    # CITATION.cff 和两版 README 里的版本号也改掉，提交
git tag v1.0.1 && git push origin main v1.0.1
```

改网页不用重新发 App，它每次打开都是从服务器拿最新的。

## 没验证过的

- 真的中文输入法。只模拟过输入法事件。
- Safari、Firefox、真的手机。手机版只在 Chrome 里按手机大小试过。
- Mac 和 Windows 的 App 只在 GitHub 的机器上自动测过，没有真人用过。

## 引用

如果 WebTerm 对你的工作有帮助，可以这样引用（GitHub 页面右边的「Cite this repository」也能直接复制）：

```bibtex
@software{zhao_webterm_2026,
  author  = {Zhao, Xunyi},
  title   = {{WebTerm}: Terminals of a Linux Machine in the Browser or a Desktop App},
  year    = {2026},
  version = {1.1.0},
  url     = {https://github.com/billzhao1030/WebTerm}
}
```

## 许可证

[MIT](LICENSE)。`static/vendor/` 里是别人的作品，各按各的许可证，文件都放在旁边：xterm.js 和 dockview 是 MIT，
JetBrains Mono、Fira Code、霞鹜文楷、Maple Mono 是 SIL OFL 1.1。
