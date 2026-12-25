# WebTerm

English | [Chinese](README.zh-CN.md)

Terminals in your browser, with desktop apps for Mac, Windows and Linux. The shells run on a Linux machine, you open them from any other computer, and they stay alive after you close the window.

![WebTerm](docs/screenshot.png)

- Every command is a card. You see at a glance whether it succeeded and how long it took, and you can fold or copy its output.
- Open many terminals, drag them into splits, and name each one. Another device shows the same layout.
- A directory tree on the right follows your `cd`, and a click on a file shows its content. Drop files on the page to upload them.
- It tells you when a long command finishes, or when Claude Code or Codex stops and waits for you.
- Full-screen programs (vim, htop, Claude Code) work as usual.
- Fonts, size, weight, colours and shortcuts are all configurable. Chinese text uses a Kai typeface by default.
- The interface is available in English and Chinese. It follows your browser, and you can switch in Settings → Appearance → Language.

## Install the server

Install it on the Linux machine you want to reach. It needs tmux and Python 3.11 or later. There is no build step and no need for root.

```bash
git clone https://github.com/billzhao1030/WebTerm.git && cd WebTerm
python3 -m pip install aiohttp
python3 server.py       # try it first: http://127.0.0.1:8822/
./autostart.sh on       # then run it as a service at boot; "off" removes it, "status" shows it
```

## Connect from another computer

Anyone who can open this page can run any command as you, so by default only the machine itself can connect. There are three ways in from outside:

| | How | Open |
|---|---|---|
| **SSH** (easiest) | On your own computer: `ssh -N -L 8822:127.0.0.1:8822 you@server` | `http://127.0.0.1:8822/` |
| **Tailscale** | Run tailscaled under your own account in userspace mode (`--tun=userspace-networking`) | `http://<server's 100.x address>:8822/` |
| **Local network** | `./autostart.sh on --lan`, with Port Board handling login, see below | `https://<server IP>:8822/` |

The usual system-wide Tailscale, which runs as root, does not work: its traffic does not arrive over your own loopback connections, so it is refused. Use SSH there.

With `--lan`, login and the certificate come from a separate project, Port Board, which must sit next to this one in `../portboard/`. It is not public yet.
Visitors who are not logged in go to `https://<IP>:8866/login` and come back afterwards. The certificate is self-signed, so browsers warn the first time.

## Install the app

Download it from [Releases](https://github.com/billzhao1030/WebTerm/releases/latest):

| System | File | First launch |
|---|---|---|
| Mac (Apple silicon) | `mac-arm64.dmg` | macOS blocks it, because the app has no paid Apple signature. Open it once, then go to System Settings → Privacy & Security and click Open Anyway at the bottom |
| Mac (Intel) | `mac-x64.dmg` | Same as above |
| Windows | `win-x64.exe` (`win-arm64.exe` on ARM) | In the blue dialog, click More info → Run anyway |
| Ubuntu, Debian | `linux-amd64.deb` | `sudo apt install ./WebTerm-*.deb` |
| Other Linux | `linux-x86_64.AppImage` | Make it executable, then double-click |

The app asks for an address the first time. Enter the server's IP, and from then on it opens straight into your terminals. The app is only a window; the terminals live on the server. Compared with a browser, it adds:

- Shortcuts that browsers keep for themselves. On a Mac the defaults are ⌘T for a new terminal, ⌘W to close, ⌘D to split and ⌘1–9 to switch.
- SF Mono on a Mac, read from the system's own Terminal app, with nothing to install.
- Self-signed certificates that you trust once. If the certificate ever changes, the app stops and tells you.
- Desktop notifications, even when the server address is plain http.

There is no package for phones and tablets. Open the page in a browser and add it to the home screen. On a phone you see one terminal at a time: the sidebar opens from the button at the top left, and a row of keys at the bottom has the ones a phone keyboard lacks (Esc, Tab, Ctrl, arrows).

## Using the page

- **Input box**: Enter runs the command and Shift+Enter adds a line. ↑ ↓ go through history; type a few letters first to see only commands that start with them. Tab completes commands and file names, and Ctrl+L clears the screen. Chinese input methods work.
- **Cards**: a green dot means success, a red dot means failure (with the exit code), and a grey dot means you stopped it. The duration is on the right. Hover for Copy output and Run again, which puts the command back in the input box. Output over 40 lines is folded; click to expand it. Each command keeps up to 5000 lines and each terminal up to 200 cards.
- **While a command runs**, your keys go straight to it (passwords, y/n, Ctrl+C) and its output streams into the card.
- **Full-screen programs** (Claude Code, nano, less, htop, ssh) switch to a classic terminal view and return to cards when they exit. If the guess is wrong, switch by hand with Raw view at the bottom right.
- **Sidebar**: lists every terminal. A green dot means a program is running, and a faded entry is running in the background without a tab; click it to open it. tmux sessions you started yourself appear at the bottom. You can attach to them, and closing the tab does not end them. Drag entries up or down to reorder them; every device shows the same order, and Alt+1–9 follows it. The sidebar can shrink to a narrow strip, and you can drag its edge to resize it.
- **Files**: open the directory tree with Files at the bottom left or Alt+E (⌘E in the Mac app). It shows the folder of the current terminal and follows it when you switch terminals or `cd`; new files appear by themselves. Click a folder to expand it, or a file to see its content (text and images). **Edit** changes text files up to 512 KB: Ctrl+S saves, the encoding and permissions stay as they were, and you are asked first if another program changed the file in the meantime. Right-click a file and choose Download to save it to your computer; a folder is packed into a `.tar.gz` on the way, and the download fails rather than leaving out files that cannot be read. Names that start with a dot are listed last; the eye at the top right hides them. Every folder shows how many items it holds, and the double-arrow button expands the whole tree by one more level. Click the path at the top to go outwards. Hover a row for two buttons: Enter runs `cd` in the terminal, and Insert puts the path in the input box, or hands it to the running program, such as Claude Code.
- **New folder and delete**: right-click a file or folder in the Files panel, or click its ⋯. The button at the top of the panel makes a folder where the terminal is. Deleting, also with the Delete key, moves things to the system trash (`~/.local/share/Trash`), and you can click Undo for a few seconds. The trash is never emptied for you, so files there still take up space.
- **Rename**: double-click a name in the sidebar or on a tab, or press F2. This renames the tmux session itself without disturbing what runs in it, and the page also follows a `tmux rename-session` from the command line. tmux cannot use `.`, `:`, `$` or a backslash, so they become underscores, and names must be unique. Terminals you have not named show their directory, with a number when several are in folders of the same name, and the second line in the sidebar shows the last command; clear a name to go back to that.
- **tmux sessions**: right-click a name in the sidebar, or click ⋯, to attach, detach, rename or delete a session, or to copy its attach command for use in another terminal. Deleting asks first.
- **Closing ends the terminal.** You have a few seconds to click Undo. If a program is still running, you are asked whether to end it or leave it in the background.
- **Splits**: drag a tab, or a terminal from the sidebar, to the left, right, top or bottom edge of another terminal. Drop it in the middle to group them as tabs, or hold **Shift** while dragging to make a floating window. Drag the dividers to resize. The Arrange menu arranges everything side by side, stacked, in a grid or as one group. The two small icons at the top right of each group open a new terminal to the right or below.
- **Search**: click the magnifier at the top right of a terminal, or press Ctrl+Shift+F (⌘F in the Mac app). It starts from the newest match; Enter goes to older ones and Shift+Enter to newer ones. In cards it covers folded output too. In your own tmux sessions it uses tmux's own search through the scrollback. Programs that take over the whole screen, such as Claude Code, keep their own history, so only what is on the screen can be found.
- **Upload**: drop files on a terminal to put them in its current directory, with the path filled in for you, or drop them on a folder in the Files panel. The upload button in that panel does the same without dragging. Existing files are never overwritten: a second `a.txt` becomes `a (1).txt`. Pack folders into one file first.
- **Notices**: when a command that took over 10 seconds ends, or Claude Code or Codex stops and waits for you, its name in the sidebar gets an orange dot and the page title shows a count. If you are not looking at the page you also get a desktop notification, once you allow it in Settings → Notices. Browsers only permit that on https or localhost addresses. Pressing a key in that terminal clears the notice on every device.
- **System monitor**: the small numbers at the bottom of the sidebar are CPU, memory, GPU and VRAM use (NVIDIA cards only). Click them to open a panel with ten minutes of history, every core, network, disks, and the processes that use the most CPU, memory or VRAM. It is a panel like any other, so you can put it next to a terminal. It reads the machine every second only while the panel is in view. Otherwise the sidebar numbers update every 15 seconds, and with no page open the server takes one reading a minute.
- **Saved commands**: click the star at the top right of a terminal, or press Alt+K, and pick one to fill it in; it runs only when you press Enter. The star on a card saves that command. Name, edit and reorder them in Settings → Saved commands. All devices share the list.
- **After a restart of the computer** your terminals come back with their names, folders and earlier output, and so do the sessions, windows and panes of your own tmux. Programs are not started again: the command that was running is typed at the prompt for you, and Claude Code gets `--continue`. This needs start at boot (see Install). If you close everything yourself, nothing comes back.
- The layout is stored on the server, so another device shows the same thing. Only the page you are using saves it.

## Settings

Click Settings at the bottom left. Changes apply at once, and each device keeps its own settings.

- **Appearance**: language (English, Chinese, or Match browser), theme (six choices, including one that follows the system with a day and a night theme of your choice), accent colour, density, corner radius, what the second line of a sidebar entry shows, and whether the sidebar shows the load.
- **Fonts**: separate choices for Latin and Chinese text, or the name of any font installed on the device; size, weight, line height and ligatures.
- **Terminal**: where new terminals start, when output folds, how long you can undo a close, times on cards, copy on select, and the cursor.
- **Files**: hidden files, sort order, folders first, and whether to ask before deleting.
- **Notices**: which events count, how long a command must run, warnings when memory, VRAM or a disk is nearly full or when the GPU stops after a long run, and an optional sound, which also works on http addresses.
- **Shortcuts**: click one and press the new keys. If they were already in use, the other action loses them.
- **App**: download the desktop app or, inside the app, switch to another computer, keep the window on top, and open it at login (Mac and Windows). You can also share the settings of one device and use them on another.

SF Mono belongs to Apple and cannot be shipped with the page. The Mac app and Safari can use it directly. Other browsers need it installed from https://developer.apple.com/fonts/ and show JetBrains Mono until then.

To add your own, edit the tables in `static/prefs.js`: themes, fonts, shortcuts and settings are one line each, and the settings window picks them up. The look of the cards is in `static/style.css`. Refresh the page to see the change; no restart is needed.

## Copy and paste

In cards, select text and press Ctrl+C or Cmd+C. Pasting into the input box works as usual, including several lines.
In full-screen programs:

| | Mac | Windows / Linux |
|---|---|---|
| Copy | Drag to select; it is copied when you let go | Drag to select; it is copied when you let go |
| When the program uses the mouse itself | Hold Option and drag, then Cmd+C | Hold Shift and drag, then Ctrl+C |
| Paste | Cmd+V | Ctrl+V or Ctrl+Shift+V |
| New line in Claude Code | Shift+Enter | Shift+Enter |

Ctrl+W, Ctrl+T and Ctrl+N belong to the browser and a page cannot take them over (the app does not have this problem). If you close the page by accident, open it again and carry on.

## What survives and what does not

| What happened | Terminals | Page |
|---|---|---|
| Browser closed, laptop asleep, network lost, WebTerm service restarted | Still running | Reconnects by itself, or comes back when you open it again, cards included |
| × on a tab, or `exit` | Ended | The tab closes |
| The server machine rebooted | Opened again with the same name, folder and earlier output. Programs that were running have stopped | Same layout |

Anything you type while disconnected is dropped, not queued, so nothing runs unexpectedly after a reconnect.

## How it works

```
input box → server.py → bash (shell.bash puts invisible marks around prompts and commands)
                         ├→ screen: drawn by xterm.js, for full-screen programs
                         └→ recording: recorder.py writes segment files → cards.js cuts them into cards at the marks
```

- Programs stay alive in a private tmux (`tmux -L webterm`, configured in `engine.conf`) that is separate from your own. Restarting the web service must not end your programs, and tmux already does that reliably, so this layer is not reinvented.
- Recordings are in `state/log/`, readable only by you, about 6 MB per terminal at most, and deleted after the terminal ends. They contain the full output of your commands.
- Commands are written to `~/.bash_history` right away, so ↑ finds them in every terminal. Commands that start with a space are not recorded.

## Who can get in

Every request, static files included, passes three checks:

1. **The address it arrived on.** Local network addresses require login. A 100.x address on a system network interface (Tailscale running as root) is dropped, because it may belong to someone else's tailnet.
   127.0.0.1 needs no password but accepts only your own user's connections. Other accounts on the machine could otherwise reach it, since binding to loopback does not stop them.
   The server looks up the uid at the other end of the connection in `/proc/net/tcp` and refuses anyone else.
   SSH forwarding and a userspace tailscaled both run under your account, so they pass.
2. **The Host header** must be an IP address, `localhost`, a machine name without dots, or `*.ts.net`. This blocks DNS rebinding.
3. **WebSockets and every request that changes something** need an Origin that matches the Host, so other web pages cannot connect behind your back.

There is no password from your own tailnet, and every device in it can get in. Do not share this machine with another tailnet, and do not turn on Funnel for it.

**Do not put port 8822 behind a reverse proxy or publish it with `ssh -R`.** A proxy running under your account looks like you to the first check.

## Start at boot

`./autostart.sh on` writes `~/.config/systemd/user/webterm.service` and starts it. To change the options, run it again, for example `./autostart.sh on --port 9000`.
The log is `logs/webterm.log`. Two details of the unit matter:

- **`KillMode=process`**: if the web service started the tmux server, that server is in the service's cgroup, and the default setting would kill every session when the service restarts.
- **PATH is copied from the shell you run the script in**, so `python3` in a new terminal is the one you normally use.

## Tests

```bash
python3 tests/test_server.py    # server, about 20 seconds
python3 tests/e2e.py            # the page in headless Chrome, fourteen groups in parallel, about 30 seconds (pip install websocket-client)
cd app && npm ci && npm test    # desktop app; without a display, run node test/app.js --headless
```

They use a temporary HOME, a temporary state directory and a private tmux, so your terminals and command history are not touched. Isolate manual experiments the same way:

```bash
HOME=/tmp/webterm-try python3 server.py --port 8899 --tmux-socket try --outside-socket try-out --state-dir /tmp/webterm-try
tmux -L try kill-server         # clean up
```

## Building the app

The app is an Electron shell in `app/`. Push a tag that starts with `v`, and GitHub Actions builds it on all three systems, launches it for testing, and publishes it to Releases:

```bash
cd app && npm version 1.0.1 --no-git-tag-version    # also update the version in CITATION.cff and both READMEs, then commit
git tag v1.0.1 && git push origin main v1.0.1
```

Changes to the page need no new app release, because the app loads the page from the server each time it opens.

## Not verified yet

- Real Chinese input methods. Only simulated input-method events were tested.
- Safari, Firefox and real phones. The phone layout was only tested in Chrome at phone size.
- The Mac and Windows apps have only been tested automatically on GitHub's machines, not by a person.

## Citation

If WebTerm helps your work, you can cite it as below, or copy the citation from "Cite this repository" on the GitHub page:

```bibtex
@software{zhao_webterm_2026,
  author  = {Zhao, Xunyi},
  title   = {{WebTerm}: Terminals of a Linux Machine in the Browser or a Desktop App},
  year    = {2026},
  version = {1.1.0},
  url     = {https://github.com/billzhao1030/WebTerm}
}
```

## License

[MIT](LICENSE). The files in `static/vendor/` are other people's work under their own licenses, which are kept next to them: xterm.js and dockview are MIT; JetBrains Mono, Fira Code, LXGW WenKai and Maple Mono are SIL OFL 1.1.
