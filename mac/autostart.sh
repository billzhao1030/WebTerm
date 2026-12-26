#!/usr/bin/env bash
# macOS 版的开机自启开关（launchd 用户代理），对应 Linux 上的 ../autostart.sh。
#
#   mac/autostart.sh on [server.py 的参数]   # 装上并立刻启动（之后每次登录自动起，挂了自动拉起）
#   mac/autostart.sh off                     # 取消自启并停掉网页服务（终端不受影响）
#   mac/autostart.sh status
set -e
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
    [ -x "$PYTHON" ] || { echo "✗ 没有 $PYTHON：先在 $ROOT 里 python3 -m venv .venv && .venv/bin/pip install aiohttp psutil"; exit 1; }
    "$PYTHON" -c 'import aiohttp, psutil' 2>/dev/null || { echo "✗ 缺依赖：$PYTHON -m pip install aiohttp psutil"; exit 1; }
    PATH="$(clean_path)" command -v tmux >/dev/null || { echo "✗ 没装 tmux：brew install tmux"; exit 1; }
    [ -x /opt/homebrew/bin/bash ] || [ -x /usr/local/bin/bash ] || { echo "✗ 系统自带的 bash 太老：brew install bash"; exit 1; }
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
    echo "✓ 已装上开机自启（登录后自动运行），日志在 $ROOT/logs/webterm.log"
    ;;
  off)
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    rm -f "$PLIST"
    echo "✓ 已取消开机自启，网页服务已停（终端照常跑）"
    ;;
  status)
    if launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; then
      launchctl print "$DOMAIN/$LABEL" | grep -E "^\s*(state|pid|last exit code) =" || true
    else
      echo "· 没装开机自启（mac/autostart.sh on）"
    fi
    ;;
  *)
    echo "用法: $0 on [参数]|off|status"; exit 1 ;;
esac
