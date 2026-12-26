<p align="center"><img src="static/icon.svg" width="88" alt=""></p>
<h1 align="center">WebTerm</h1>

<p align="center">
  <strong>The terminals of your Linux machine or Mac, in any browser or a desktop app.</strong><br>
  Every command is a card. Every terminal keeps running when you close the window.<br>
  Leave your laptop, open your phone, and carry on.
</p>

<p align="center">
  <a href="https://github.com/billzhao1030/WebTerm/releases/latest"><img src="https://img.shields.io/github/v/release/billzhao1030/WebTerm?color=0969da&label=release" alt="Latest release"></a>
  <a href="https://github.com/billzhao1030/WebTerm/actions/workflows/build.yml"><img src="https://github.com/billzhao1030/WebTerm/actions/workflows/build.yml/badge.svg?branch=main" alt="Build"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-3b3978" alt="Python 3.11 or later">
  <img src="https://img.shields.io/badge/build%20step-none-2d6a4f" alt="No build step">
  <img src="https://img.shields.io/badge/server-Linux%20%7C%20Mac-5b3a8c" alt="The server runs on Linux and Mac">
  <img src="https://img.shields.io/badge/app-Mac%20%7C%20Windows%20%7C%20Linux-1f4e79" alt="Apps for Mac, Windows and Linux">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-444" alt="MIT license"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="https://github.com/billzhao1030/WebTerm/releases/latest">Download the app</a> ·
  <a href="docs/guide.md">User guide</a> ·
  <a href="README.zh-CN.md">Chinese</a>
</p>

<p align="center">
  <img src="docs/images/main.png" width="960" alt="Two terminals side by side with their commands as cards, a sidebar on the left and a directory tree on the right">
</p>

---

## Why

You have a strong machine, and you are usually sitting at another one. SSH gets you in, but the
connection drops when the laptop sleeps, output scrolls into one long wall of text, and moving a file or
checking the GPU means one more tool. WebTerm puts all of that on one page.

| Working on a remote machine | With WebTerm |
|---|---|
| The laptop sleeps or the network drops | Programs keep running. The page reconnects by itself. |
| Which command failed, and where does its output start? | One card per command, with a green or red dot, the time it took, and a copy button. |
| A long run ends while you are elsewhere | You get a notice. The same happens when Claude Code or Codex waits for you. |
| You need to look at a file, change a line, or copy something over | A directory tree beside the terminal. Click to view, edit in place, drag to upload. |
| You want to draft a command, or jot something down | Notes beside the terminal. One click sends a line to the prompt. |
| Is the GPU still busy? | Live numbers in the sidebar, and a full monitor one click away. |
| You move from the desktop to a laptop or a phone | The same terminals, in the same layout. |
| The machine restarts | Terminals come back with their names, folders and earlier output. |

## Looks like

<table>
  <tr>
    <td width="50%" align="center"><strong>Watch the machine next to your work</strong></td>
    <td width="50%" align="center"><strong>Edit a file without leaving the page</strong></td>
  </tr>
  <tr>
    <td><img src="docs/images/monitor.png" alt="System monitor beside a terminal, with CPU, memory, GPU, VRAM, cores and network"></td>
    <td><img src="docs/images/edit.png" alt="A Python file open in the editor, with the directory tree on the right"></td>
  </tr>
</table>

<p align="center"><strong>Write it in a note first, then send it to the terminal</strong></p>
<p align="center"><img src="docs/images/notes.png" width="860" alt="Notes beside a terminal, with a list in folders on the left and the open note on the right"></p>

<p align="center"><strong>Your own tmux sessions, dressed up, with a pet that types along</strong></p>
<p align="center"><img src="docs/images/tmux.png" width="860" alt="A tmux session with three panes in the Bubu and Dudu style, with small bears and pandas along the top bar and on the status bar"></p>

<table>
  <tr>
    <td width="74%" align="center"><strong>Six themes, and your saved commands on Alt+K</strong></td>
    <td width="26%" align="center"><strong>On a phone</strong></td>
  </tr>
  <tr>
    <td><img src="docs/images/dark.png" alt="Dark theme with the menu of saved commands open"></td>
    <td align="center"><img src="docs/images/phone.png" width="230" alt="Phone layout showing one terminal at a time"></td>
  </tr>
</table>

<sub>The terminals in these pictures ran in a demo folder. The machine load is sample data.</sub>

## What you get

**Terminals**

- **Real bash, not an imitation.** Your aliases, functions and history are there, and vim, htop, ssh and Claude Code work as usual.
- **Splits, tabs and floating windows.** Drag a terminal to any edge. Name it, reorder it, find it again from any device.
- **Your own tmux sessions too.** They appear in the sidebar, and you can attach to them, rename them or leave them alone.
- **tmux without the prefix key.** Add, close and even out panes with one click or one shortcut, and drag the borders between them.
- **Search** the output of a terminal, folded cards included.

**Files**

- **A directory tree that follows your `cd`**, with view, edit, upload, download, new folder, and delete with undo.
- **Safe edits.** Encoding and permissions stay as they were, and a change made elsewhere is never overwritten silently.

**Notes**

- **Jot things down without losing them.** Keep as many notes as you like. They save as you type, on every device, with search, pins, folders, and 30 days to undo a delete.
- **Send to the terminal in one click.** The line under the cursor, or the lines you selected. Nothing runs until you press Enter.

**Staying informed**

- **Notices** when a long command ends, an AI agent waits for you, memory or a disk is nearly full, or the GPU stops after a long run.
- **System monitor** with ten minutes of history for CPU, memory, GPU, VRAM and network, plus the busiest processes.

**Making it yours**

- **Six themes, separate Latin and Chinese fonts, and every shortcut** can be changed in Settings.
- **Nine styles for the tmux status bar**, or one you make yourself, for the bar alone or the whole page.
- **Bubu and Dudu**, a bear and a panda. They run while a program prints, sleep when it is quiet, and type when you type. Off until you pick them in Settings → tmux.
- **English and Chinese** interface.
- **Light.** With no page open, the server takes about 0.15% of one CPU core and 44 MB of memory (measured on a 32-thread desktop).

## Quick start

Install it on the machine you want to reach.

**Linux.** It needs `tmux` and Python 3.11 or later, but no root.

```bash
git clone https://github.com/billzhao1030/WebTerm.git
cd WebTerm
python3 -m pip install aiohttp
./autostart.sh on --lan
```

**Mac.** With [Homebrew](https://brew.sh). The bash that comes with macOS is too old, so WebTerm uses the one from Homebrew.

```bash
brew install tmux bash python
git clone https://github.com/billzhao1030/WebTerm.git
cd WebTerm
python3 -m venv .venv
.venv/bin/pip install aiohttp psutil
./autostart.sh on --lan
```

It starts now and again by itself after a restart, and tells you where to go:

```
Open WebTerm at:
  http://127.0.0.1:8822/   (this machine)
  https://192.168.1.20:8822/
  https://100.101.102.103:8822/   (Tailscale)

Password: xxxx-xxxx-xxxx-xxxx
```

**Open any of these addresses from another computer, type the password once, and you are in.** The local network address and
the Tailscale address both work. The certificate is self-signed, so the browser warns you the first time; choose to continue.

| You want to | Run |
|---|---|
| Just try it on this machine | `python3 server.py` |
| Set your own password | Settings → Access in the page, or `python3 server.py --password` |
| Skip the password, on a network where you trust everyone | `./autostart.sh on --lan --login none` |
| Keep it off the network and come in through SSH | `./autostart.sh on`, then `ssh -N -L 8822:127.0.0.1:8822 you@server` on your own computer |
| Remove the service | `./autostart.sh off` |

On a Mac, use `.venv/bin/python` where the table says `python3`. A sleeping Mac cannot be reached, so [keep it awake](docs/guide.md#on-a-mac).

> [!WARNING]
> Whoever gets in can run any command as you. Do not put WebTerm on the public internet, and use `--login none` only where you trust every device.

The guide has more on [every way in](docs/guide.md#connect-from-another-computer) and [who is let in](docs/guide.md#who-can-get-in).

## Get the app

The browser is enough. The app adds shortcuts that browsers keep for themselves (⌘T, ⌘W), SF Mono on a Mac, and desktop
notifications over plain http. It asks for the server's address once.

| System | Download from [Releases](https://github.com/billzhao1030/WebTerm/releases/latest) |
|---|---|
| Mac | `mac-arm64.dmg` for Apple silicon, `mac-x64.dmg` for Intel |
| Windows | `win-x64.exe`, or `win-arm64.exe` on ARM |
| Ubuntu, Debian | `linux-amd64.deb` |
| Other Linux | `linux-x86_64.AppImage` |
| Phone, tablet | Open the page and add it to the home screen |

The apps are not signed, so Mac and Windows warn you the first time. [How to open them](docs/guide.md#the-desktop-app)

## How it works

```
input box → server.py → bash (shell.bash puts invisible marks around prompts and commands)
                         ├→ screen:    xterm.js draws it, for full-screen programs
                         └→ recording: cards.js cuts it into cards at the marks
```

- **A private tmux keeps programs alive**, so restarting the web service never ends them. It is separate from your own tmux.
- **The server is plain Python with one dependency**, `aiohttp`, plus `psutil` on a Mac. The page is plain JavaScript, with no bundler and nothing to compile.
- **Everything stays on your machine.** There is no account, no cloud service and no tracking.

```
.
├── server.py          Web server, terminals, files, access checks
├── recorder.py        Records output so cards survive a reload
├── login.py           Password and certificate
├── revive.py          Brings terminals back after a restart
├── splits.py          Works out even tmux panes
├── shell.bash         Marks around prompts and commands
├── sysmon/            System monitor
├── macos.py, mac/     What a Mac does differently, and its start scripts
├── static/            The page: cards, files, settings, themes
├── app/               Desktop app (Electron)
└── tests/             Server, browser and app tests
```

## Status

WebTerm is young. It is developed and used on one Ubuntu machine, and the server for Mac is new. Each push is tested on GitHub: the server on Linux and Mac, and the apps on Mac, Windows and Linux.
Safari, Firefox, real phones and real Chinese input methods have not been tested by hand yet. [Reports are welcome](https://github.com/billzhao1030/WebTerm/issues).

To run the tests or build the app yourself, see [Development](docs/guide.md#development).

## Citation

If WebTerm helps your work, you can cite it:

```bibtex
@software{zhao_webterm_2026,
  author  = {Zhao, Xunyi},
  title   = {{WebTerm}: Terminals of a Linux Machine in the Browser or a Desktop App},
  year    = {2026},
  version = {1.5.0},
  url     = {https://github.com/billzhao1030/WebTerm}
}
```

## License

[MIT](LICENSE). WebTerm stands on [xterm.js](https://xtermjs.org), [dockview](https://dockview.dev) and [tmux](https://github.com/tmux/tmux).
The files in `static/vendor/` keep their own licenses: xterm.js and dockview are MIT, and the fonts JetBrains Mono, Fira Code, LXGW WenKai and Maple Mono are SIL OFL 1.1.
