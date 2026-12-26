#!/usr/bin/env bash
# macOS 版的开机自启开关（launchd 用户代理），对应 Linux 上的 ../autostart.sh。
#
#   mac/autostart.sh on [server.py 的参数]   # 装上并立刻启动（之后每次登录自动起，挂了自动拉起）
#   mac/autostart.sh off                     # 取消自启并停掉网页服务（终端不受影响）
#   mac/autostart.sh status
set -e
say() { case "${LC_ALL:-$LANG}" in zh*) echo "$1" ;; *) echo "$2" ;; esac; }
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LABEL=com.webterm.server
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
PYTHON="$ROOT/.venv/bin/python"
DOMAIN="gui/$(id -u)"

# 干净的 PATH：Homebrew 的 bash/tmux 排在系统的前面
clean_path() {
  local out="" dir
  for dir in "$HOME/.local/bin" /opt/homebrew/bin /opt/homebrew/sbin /opt/miniconda3/bin /usr/local/bin /usr/bin /bin /usr/sbin /sbin; do
    [ -d "$dir" ] && out="${out:+$out:}$dir"
  done
  echo "$out"
}

xml() { sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g' <<<"$1"; }

case "${1:-status}" in
  on)
    shift
    [ -x "$PYTHON" ] || { say "✗ 没有 $PYTHON：先在 $ROOT 里运行 python3 -m venv .venv && .venv/bin/pip install aiohttp psutil" "✗ $PYTHON is missing: in $ROOT, run python3 -m venv .venv && .venv/bin/pip install aiohttp psutil"; exit 1; }
    "$PYTHON" -c 'import aiohttp, psutil' 2>/dev/null || { say "✗ 缺依赖：$PYTHON -m pip install aiohttp psutil" "✗ Packages are missing: $PYTHON -m pip install aiohttp psutil"; exit 1; }
    PATH="$(clean_path)" command -v tmux >/dev/null || { say "✗ 没装 tmux：brew install tmux" "✗ tmux is not installed: brew install tmux"; exit 1; }
    [ -x /opt/homebrew/bin/bash ] || [ -x /usr/local/bin/bash ] || { say "✗ 系统自带的 bash 太老：brew install bash" "✗ The bash that comes with macOS is too old: brew install bash"; exit 1; }
    (cd "$ROOT" && "$PYTHON" server.py --check "$@")
    echo
    mkdir -p "$(dirname "$PLIST")" "$ROOT/logs"
    args=""
    for a in "$PYTHON" "$ROOT/server.py" "$@"; do args+="    <string>$(xml "$a")</string>"$'\n'; done
    cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!-- 由 $(xml "$ROOT")/mac/autostart.sh 生成，改参数请重新跑它 -->
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
$args  </array>
  <key>WorkingDirectory</key><string>$(xml "$ROOT")</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>$(clean_path)</string>
    <key>LANG</key><string>${LANG:-en_US.UTF-8}</string>
    <key>PYTHONUNBUFFERED</key><string>1</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <!-- 非正常退出就拉起来，相当于 Restart=on-failure -->
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
  <key>ThrottleInterval</key><integer>3</integer>
  <!-- 只停网页服务自己，tmux 里的终端照常跑，相当于 KillMode=process -->
  <key>AbandonProcessGroup</key><true/>
  <key>StandardOutPath</key><string>$(xml "$ROOT")/logs/webterm.log</string>
  <key>StandardErrorPath</key><string>$(xml "$ROOT")/logs/webterm.log</string>
</dict>
</plist>
PLIST
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    # 把手动起的（比如点图标起的）那份先停掉，免得端口被占
    pkill -f "$ROOT/server.py" 2>/dev/null || true
    sleep 1
    launchctl bootstrap "$DOMAIN" "$PLIST"
    launchctl enable "$DOMAIN/$LABEL"
    say "✓ 已经在跑了，以后登录这台 Mac 就自动启动。日志在 $ROOT/logs/webterm.log" "✓ Running, and it starts whenever you log in to this Mac. Log: $ROOT/logs/webterm.log"
    ;;
  off)
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    rm -f "$PLIST"
    say "✓ 已取消开机自启，网页服务已停（终端照常跑）" "✓ Removed. The web service has stopped, and your terminals keep running"
    ;;
  status)
    if launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; then
      launchctl print "$DOMAIN/$LABEL" | grep -E "^\s*(state|pid|last exit code) =" || true
    else
      say "· 没装开机自启（./autostart.sh on）" "· Not installed (./autostart.sh on)"
    fi
    ;;
  *)
    say "用法: $0 on [参数]|off|status" "Usage: $0 on [options]|off|status"; exit 1 ;;
esac
