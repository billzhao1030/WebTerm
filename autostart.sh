#!/usr/bin/env bash
# WebTerm 开机自启的开关（systemd 用户服务）。在 Mac 上会转给 mac/autostart.sh，用法一样。
#
#   ./autostart.sh on [server.py 的参数]   # 装上并立刻启动（之后开机自动起，挂了 3 秒后自动拉起）
#   ./autostart.sh off                     # 取消自启并停掉网页服务（终端不受影响）
#   ./autostart.sh status
set -e
[ "$(uname)" = Darwin ] && exec "$(dirname "$0")/mac/autostart.sh" "$@"
say() { case "${LC_ALL:-$LANG}" in zh*) echo "$1" ;; *) echo "$2" ;; esac; }
ROOT="$(cd "$(dirname "$0")" && pwd)"
UNIT_DIR="$HOME/.config/systemd/user"
UNIT="$UNIT_DIR/webterm.service"

case "${1:-status}" in
  on)
    shift
    PYTHON="$(command -v python3)"
    "$PYTHON" -c 'import aiohttp' 2>/dev/null || { say "✗ $PYTHON 里没有 aiohttp：$PYTHON -m pip install aiohttp" "✗ $PYTHON has no aiohttp: $PYTHON -m pip install aiohttp"; exit 1; }
    command -v tmux >/dev/null || { say "✗ 没装 tmux" "✗ tmux is not installed"; exit 1; }
    (cd "$ROOT" && "$PYTHON" server.py --check "$@") # 参数不对就停在这里；第一次的密码也在这里显示，不会写进日志
    echo
    mkdir -p "$UNIT_DIR" "$ROOT/logs"
    rm -f "$UNIT" # 以前是个链接，别顺着它写到别处
    cat > "$UNIT" <<UNIT
# 由 $ROOT/autostart.sh 生成，改参数请重新跑它
[Unit]
Description=WebTerm, terminals in your browser

[Service]
Type=simple
WorkingDirectory=$ROOT
# 如果 tmux server 是由这个服务拉起来的，新会话的环境就从这里来，所以照抄你终端里的 PATH
Environment="PATH=$PATH"
Environment=LANG=${LANG:-C.UTF-8}
Environment=PYTHONUNBUFFERED=1
ExecStart="$PYTHON" server.py $*
Restart=on-failure
RestartSec=3
# 只杀网页服务自己。tmux server 如果是它拉起来的，就在这个 cgroup 里，
# 默认的 control-group 会在重启服务时把所有会话一起杀掉。
KillMode=process
StandardOutput=append:$ROOT/logs/webterm.log
StandardError=inherit

[Install]
WantedBy=default.target
UNIT
    systemctl --user daemon-reload
    systemctl --user enable webterm.service
    systemctl --user restart webterm.service
    [ "$(loginctl show-user "$USER" -p Linger --value 2>/dev/null)" = yes ] \
      || say "⚠ 没开 linger：只有登录后才会启动。要真正开机自启：sudo loginctl enable-linger $USER" "⚠ Lingering is off, so WebTerm starts only after you log in. To start it at boot: sudo loginctl enable-linger $USER"
    systemctl --user --no-pager status webterm.service | head -5
    ;;
  off)
    systemctl --user disable --now webterm.service 2>/dev/null || true
    rm -f "$UNIT"
    systemctl --user daemon-reload
    say "✓ 已取消开机自启，网页服务已停（终端照常跑）" "✓ Removed. The web service has stopped, and your terminals keep running"
    ;;
  status)
    systemctl --user is-enabled webterm.service 2>/dev/null && \
      systemctl --user --no-pager status webterm.service | head -5 || say "· 没装开机自启（./autostart.sh on）" "· Not installed (./autostart.sh on)"
    ;;
  *)
    say "用法: $0 on [参数]|off|status" "Usage: $0 on [options]|off|status"; exit 1 ;;
esac
