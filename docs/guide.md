# WebTerm user guide

[Back to the README](../README.md) · [Chinese](guide.zh-CN.md)

Everything the README leaves out. Read it when you need it.

- [Connect from another computer](#connect-from-another-computer)
- [The desktop app](#the-desktop-app)
- [Using the page](#using-the-page)
- [Settings](#settings)
- [Copy and paste](#copy-and-paste)
- [What survives and what does not](#what-survives-and-what-does-not)
- [Who can get in](#who-can-get-in)
- [Start at boot](#start-at-boot)
- [On a Mac](#on-a-mac)
- [What is stored](#what-is-stored)
- [Development](#development)

## Connect from another computer

| | On the server | Open |
|---|---|---|
| **Local network or Tailscale** (easiest) | `./autostart.sh on --lan` | `https://<any IP of the server>:8822/` |
| **SSH** | `./autostart.sh on` | Run `ssh -N -L 8822:127.0.0.1:8822 you@server` on your own computer, then open `http://127.0.0.1:8822/` |

### With --lan

- **Addresses.** WebTerm listens on every IPv4 address of the machine, including the 100.x address of Tailscale. `python3 server.py --lan --check` prints them again. Typing `IP:8822` is enough, because plain http is sent on to https.
- **Password.** The first start makes one and shows it once. Each device types it once and stays logged in for 90 days. Change it in Settings → Access, or with `python3 server.py --password`. The new one works at once and logs the other devices out.
- **Certificate.** It is self-signed, so browsers warn the first time. The desktop app asks once and then remembers it.
- **Nothing loads?** A firewall may be in the way. With ufw, run `sudo ufw allow 8822/tcp`. On a Mac, allow incoming connections for Python in System Settings → Network → Firewall.
- **No password.** `--login none` lets everyone in who can reach the port. That is everyone on the same Wi-Fi, so use it only on a network where you trust every device.

### Tailscale without --lan

If `tailscaled` runs under your own account in userspace mode (`--tun=userspace-networking`), its traffic arrives as your own local connection. Then `http://<100.x address>:8822/` works without `--lan` and without a password.

### Port Board

If the author's Port Board project sits next to this one in `../portboard/`, `--lan` uses its login instead of a password, and the 100.x address stays closed. Port Board is not public, so you can ignore this. `--login password` turns it off.

## The desktop app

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

The question mark beside the WebTerm name opens a one-page help, which also shows the address to open on another device.

### Commands and cards

#### Input box

Enter runs the command and Shift+Enter adds a line. ↑ ↓ go through history; type a few letters first to see only commands that start with them. Tab completes commands and file names, and Ctrl+L clears the screen. Chinese input methods work.

#### Cards

A green dot means success, a red dot means failure (with the exit code), and a grey dot means you stopped it. The duration is on the right. Hover for Copy output and Run again, which puts the command back in the input box. Output over 40 lines is folded; click to expand it. Each command keeps up to 5000 lines and each terminal up to 200 cards.

#### While a command runs

Your keys go straight to it (passwords, y/n, Ctrl+C) and its output streams into the card.

#### Full-screen programs

Programs such as Claude Code, nano, less, htop and ssh switch to a classic terminal view and return to cards when they exit. If the guess is wrong, switch by hand with Raw view at the bottom right.

#### Saved commands

Click the star at the top right of a terminal, or press Alt+K, and pick one to fill it in; it runs only when you press Enter. The star on a card saves that command. Name, edit and reorder them in Settings → Saved commands. All devices share the list.

#### Search

Click the magnifier at the top right of a terminal, or press Ctrl+Shift+F (⌘F in the Mac app). It starts from the newest match; Enter goes to older ones and Shift+Enter to newer ones. In cards it covers folded output too. In your own tmux sessions it uses tmux's own search through the scrollback. Programs that take over the whole screen, such as Claude Code, keep their own history, so only what is on the screen can be found.

### Terminals

#### Sidebar

Lists every terminal. A green dot means a program is running, and a faded entry is running in the background without a tab; click it to open it. tmux sessions you started yourself appear at the bottom. You can attach to them, and closing the tab does not end them. Drag entries up or down to reorder them; every device shows the same order, and Alt+1–9 follows it. The sidebar can shrink to a narrow strip, and you can drag its edge to resize it.

#### Splits

Drag a tab, or a terminal from the sidebar, to the left, right, top or bottom edge of another terminal. Drop it in the middle to group them as tabs, or hold **Shift** while dragging to make a floating window. Drag the dividers to resize. The Arrange menu arranges everything side by side, stacked, in a grid or as one group. The two small icons at the top right of each group open a new terminal to the right or below.

#### Rename

Double-click a name in the sidebar or on a tab, or press F2. This renames the tmux session itself without disturbing what runs in it, and the page also follows a `tmux rename-session` from the command line. tmux cannot use `.`, `:`, `$` or a backslash, so they become underscores, and names must be unique. Terminals you have not named show their directory, with a number when several are in folders of the same name, and the second line in the sidebar shows the last command; clear a name to go back to that.

#### tmux sessions

Right-click a name in the sidebar, or click ⋯, to attach, detach, rename or delete a session, or to copy its attach command for use in another terminal. Deleting asks first.

While such a session is in front, three buttons appear to the right of the tabs:

| Button | Default key | What it does |
| --- | --- | --- |
| Add a pane | Alt+Shift+D | Like tmux's Ctrl+B %, in the same folder, and then makes that row even |
| Close the pane | Alt+Shift+C | Closes the pane in use and makes the rest of its row even. It asks first if a program is running, or if the window or session would go too |
| Make even | Alt+Shift+E | Gives every row and column in the window equal parts |

Adding and closing leave the other rows and columns as they are. Change the keys in Settings → Shortcuts.

**Windows** have keys too, while a tmux session is in front:

| Default key | What it does |
| --- | --- |
| Alt+Shift+0 to Alt+Shift+9 | Goes to the window with that number on the status line. If it is the next number not in use, a new window opens in the same folder |
| Alt+Left, Alt+Right (⌘← and ⌘→ on a Mac) | Goes to the previous or next window, and around at the end |

The + after the window names adds one with the mouse. Programs inside tmux do not receive these keys. Away from a Mac, use Alt+B and Alt+F to move by word there, or change the keys in Settings.

**The green line at the bottom** can look different. Settings → tmux has nine styles: match the theme, Bubu and Dudu, hearts, milk tea, bamboo grove, picnic, candy, starry night and meadow. With **Your own** you pick the two background colours, the colour of the current window and a pattern. You can also hide the session name, the title or the clock. A small pet can live on the line: Bubu the bear, Dudu the panda, the two together, a cat, a Shiba, a duck or a dinosaur, in three sizes. A slider sets how fast it runs. The line itself comes in three heights, and the terminal gives up the space for it. **Where it shows** spreads the style to the area around the terminal or to the whole site, which is the default. **Theme strength** makes the whole style lighter or stronger, and **Inside the terminal** sets how much of it reaches the terminal background; 0 leaves that as it was. **Pattern strength** makes the pattern bolder or fainter. Bubu and Dudu also sit in the free part of the **top bar**, to the right of the tabs. They stay still, except the two at their laptops, who type along when you type. In Settings → tmux you pick who sits there, the cat, the Shiba, the duck and the dinosaur included, and in the bar itself you drag them left or right to where you want them. They come in three sizes, and the bar grows with them. When the window is split, only the topmost tab rows have them. On the status line Bubu takes out a laptop too when you type; you can have Dudu do it, or both, or turn it off. The pet runs while the terminal prints output, hops when a long job is done, and sleeps when all is quiet. Clicking a window name still switches to it. This only changes what WebTerm shows and leaves your tmux settings alone. It works with tmux's default status line; if you changed yours in `tmux.conf`, or tmux is asking something there, you see the original. With reduced motion turned on in your system, the pet stays still.

In a window split into panes, move the mouse near a border. The line lights up, and you can drag it without hitting that exact character. This needs tmux's mouse mode (`set -g mouse on`). To select text right next to a border, hold Shift, or Option on a Mac.

#### Closing a terminal

Closing a tab ends its terminal. You have a few seconds to click Undo. If a program is still running, you are asked whether to end it or leave it in the background.

#### After a restart

Your terminals come back with their names, folders and earlier output, and so do the sessions, windows and panes of your own tmux. Programs are not started again: the command that was running is typed at the prompt for you, and Claude Code gets `--continue`. This needs start at boot (see Install). If you close everything yourself, nothing comes back.

#### Layout

The layout is stored on the server, so another device shows the same thing. Only the page you are using saves it.

### Files

#### The directory tree

Open it with Files at the bottom left or Alt+E (⌘E in the Mac app).

- **It follows the terminal.** It shows the folder of the current terminal, also after you switch terminals or `cd`. New files appear by themselves. Click the path at the top to go outwards.
- **Find your way.** Click a folder to expand it. Every folder shows how many items it holds, and the double-arrow button expands the whole tree by one more level. Names that start with a dot are listed last, and the eye at the top right hides them.
- **View.** Click a file to see its content (text and images).
- **Edit** changes text files up to 512 KB. Ctrl+S saves, and the encoding and permissions stay as they were. You are asked first if another program changed the file in the meantime.
- **Download.** Right-click a file and choose Download. A folder is packed into a `.tar.gz` on the way, and the download fails rather than leaving out files that cannot be read.
- **Use it in the terminal.** Hover a row for two buttons. Enter runs `cd` in the terminal, and Insert puts the path in the input box, or hands it to the running program, such as Claude Code.

#### New folder and delete

Right-click a file or folder in the Files panel, or click its ⋯. The button at the top of the panel makes a folder where the terminal is. Deleting, also with the Delete key, asks first, then moves things to the system trash (`~/.local/share/Trash`), and you can click Undo for a few seconds. The trash is never emptied for you, so files there still take up space.

#### Upload

Drop files on a terminal to put them in its current directory, with the path filled in for you, or drop them on a folder in the Files panel. The upload button in that panel does the same without dragging. Existing files are never overwritten: a second `a.txt` becomes `a (1).txt`. Pack folders into one file first.

### Notes

Click Notes in the sidebar or press Alt+J, and press it again to go back to the terminal. The + beside it, or Alt+Shift+J, starts a new note. Notes open in a panel, like a terminal, so you can drag them to any side.

- **Write.** Plain text, and the first line is the title. Notes are saved on the server as you type and shared by all devices. If one cannot be saved, a red line at the top says so, and it is saved once the connection is back.
- **Send to a terminal.** Use the button at the bottom, or Ctrl+Enter (⌘+Enter on a Mac). It sends the line under the cursor, or the selection if there is one, to the terminal you used last. The button shows its name. Nothing runs until you press Enter. If a program such as Claude Code is running there, it receives the text as if you had pasted it.
- **Organize.** Right-click a note in the list to pin it, move it to a folder, copy it or delete it. Click “All notes” above the list to switch, create or rename folders. Search covers every folder.
- **Deleted notes** stay in Recently deleted for 30 days, where you can restore them or delete them for good.
- If two devices change the same note at the same time, both versions are kept. A note can hold up to 512 KB.

### Keeping an eye on things

#### Notices

When a command that took over 10 seconds ends, or Claude Code or Codex stops and waits for you, its name in the sidebar gets an orange dot and the page title shows a count. If you are not looking at the page you also get a desktop notification, once you allow it in Settings → Notices. Browsers only permit that on https or localhost addresses. Pressing a key in that terminal clears the notice on every device.

#### System monitor

The small numbers at the bottom of the sidebar are CPU, memory, GPU and VRAM use (NVIDIA cards only). Click them to open a panel with ten minutes of history, every core, network, disks, and the processes that use the most CPU, memory or VRAM. It is a panel like any other, so you can put it next to a terminal. It reads the machine every second only while the panel is in view. Otherwise the sidebar numbers update every 15 seconds, and with no page open the server takes one reading a minute.

## Settings

Click Settings at the bottom left. Changes apply at once, and each device keeps its own settings.

- **Appearance**: language (English, Chinese, or Match browser), theme (six choices, including one that follows the system with a day and a night theme of your choice), accent colour, density, corner radius, what the second line of a sidebar entry shows, and whether the sidebar shows the load.
- **Fonts**: separate choices for Latin and Chinese text, or the name of any font installed on the device; size, weight, line height and ligatures.
- **Terminal**: where new terminals start, when output folds, how long you can undo a close, times on cards, copy on select, and the cursor.
- **tmux**: how the status bar of your own tmux sessions looks, and the pet on it.
- **Files**: hidden files, sort order, folders first, and whether to ask before deleting, which is on unless you turn it off.
- **Notices**: which events count, how long a command must run, warnings when memory, VRAM or a disk is nearly full or when the GPU stops after a long run, and an optional sound, which also works on http addresses.
- **Shortcuts**: click one and press the new keys. If they were already in use, the other action loses them.
- **Access**: the addresses other devices can open, and changing the password. From the server itself, the old password is not needed.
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

## Who can get in

Every request, static files included, passes three checks:

1. **The address it arrived on.** Without `--lan`, only 127.0.0.1 is open. With it, every other address requires login, unless you chose `--login none`. After a wrong password the next try from that address has to wait a second.
   127.0.0.1 needs no password but accepts only your own user's connections. Other accounts on the machine could otherwise reach it, since binding to loopback does not stop them.
   The server looks up the uid at the other end of the connection in `/proc/net/tcp` (on a Mac, in the kernel's own table of connections) and refuses anyone else.
   SSH forwarding and a userspace tailscaled both run under your account, so they pass.
2. **The Host header** must be an IP address, `localhost`, a machine name without dots, or `*.ts.net`. This blocks DNS rebinding.
3. **WebSockets and every request that changes something** need an Origin that matches the Host, so other web pages cannot connect behind your back.

With a userspace tailscaled there is no password, and every device in your tailnet can get in. Do not share the machine with another tailnet then, and never turn on Funnel for it.

**Do not put port 8822 behind a reverse proxy or publish it with `ssh -R`.** A proxy running under your account looks like you to the first check.

## Start at boot

`./autostart.sh on` writes `~/.config/systemd/user/webterm.service` and starts it. To change the options, run it again, for example `./autostart.sh on --port 9000`.
The log is `logs/webterm.log`. Two details of the unit matter:

- **`KillMode=process`**: if the web service started the tmux server, that server is in the service's cgroup, and the default setting would kill every session when the service restarts.
- **PATH is copied from the shell you run the script in**, so `python3` in a new terminal is the one you normally use.

## On a Mac

[Installing it](../README.md#quick-start) takes Homebrew's `tmux` and `bash`, and a virtual environment in `.venv`. After that the same `./autostart.sh on`, `off` and `status` work, with a few differences:

- **It starts when you log in, not at boot.** The script writes `~/Library/LaunchAgents/com.webterm.server.plist`. After a restart, someone has to log in to the Mac first.
- **A sleeping Mac cannot be reached.** Turn on "Prevent automatic sleeping when the display is off" in System Settings → Energy, or in Battery → Options on a laptop. A laptop with its lid closed still sleeps, unless it has power and an external display.
- **New terminals run bash**, also if your own shell is zsh. They read `~/.bash_profile`, not `~/.zshrc`.
- **An icon to click.** `mac/make-app.sh` makes a small app and puts a shortcut on the desktop. It starts the server if needed and opens the page. This is not the [desktop app](#the-desktop-app), which connects to any server.
- **Deleted files go to `~/.local/share/Trash/files`**, not to the Trash in the Dock. Undo works as usual, but Empty Trash does not remove them.
- **No GPU numbers** in the system monitor, because they come from `nvidia-smi`.

## What is stored

- Programs stay alive in a private tmux (`tmux -L webterm`, configured in `engine.conf`) that is separate from your own. Restarting the web service must not end your programs, and tmux already does that reliably, so this layer is not reinvented.
- Notes are in `state/notes/`, one JSON file each. Only you can read them, but they are not encrypted, so do not keep passwords there.
- Recordings are in `state/log/`, readable only by you, about 6 MB per terminal at most, and deleted after the terminal ends. They contain the full output of your commands.
- Commands are written to `~/.bash_history` right away, so ↑ finds them in every terminal. Commands that start with a space are not recorded.

## Development

### Tests

```bash
python3 tests/test_server.py    # server, about 40 seconds
python3 tests/e2e.py            # the page in headless Chrome, seventeen groups in parallel, about 30 seconds (pip install websocket-client)
cd app && npm ci && npm test    # desktop app; without a display, run node test/app.js --headless
```

They use a temporary HOME, a temporary state directory and a private tmux, so your terminals and command history are not touched. Isolate manual experiments the same way:

```bash
HOME=/tmp/webterm-try python3 server.py --port 8899 --tmux-socket try --outside-socket try-out --state-dir /tmp/webterm-try
tmux -L try kill-server         # clean up
```

### Building the app

The app is an Electron shell in `app/`. Push a tag that starts with `v`, and GitHub Actions builds it on all three systems, launches it for testing, and publishes it to Releases:

```bash
cd app && npm version 1.0.1 --no-git-tag-version    # also update the version in CITATION.cff and both READMEs, then commit
git tag v1.0.1 && git push origin main v1.0.1
```

Changes to the page need no new app release, because the app loads the page from the server each time it opens.

### Screenshots

`python3 tests/screenshots.py` takes the pictures in `docs/images/` again, in both languages. It runs terminals in a demo folder and shows sample data in the system monitor.
