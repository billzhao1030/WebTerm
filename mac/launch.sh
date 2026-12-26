#!/usr/bin/env bash
# 点桌面图标时跑的：服务没起就把它起来，然后用 Chrome 打开页面。
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PORT="${WEBTERM_PORT:-8822}"
URL="http://127.0.0.1:$PORT/"
LABEL=com.webterm.server
DOMAIN="gui/$(id -u)"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/opt/homebrew/sbin:/opt/miniconda3/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export LANG="${LANG:-en_US.UTF-8}"

up() { curl -s -o /dev/null --max-time 1 "$URL"; }

if ! up; then
  if launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; then
    launchctl kickstart "$DOMAIN/$LABEL"           # 装了开机自启：让 launchd 起
  else
    mkdir -p "$ROOT/logs"                          # 没装：自己在后台起一份
    (cd "$ROOT" && nohup "$ROOT/.venv/bin/python" "$ROOT/server.py" --port "$PORT" >>"$ROOT/logs/webterm.log" 2>&1 &)
  fi
  for _ in $(seq 1 40); do up && break; sleep 0.25; done
fi

if up; then
  open -a "Google Chrome" "$URL" 2>/dev/null || open "$URL"
else
  case "$(defaults read -g AppleLocale 2>/dev/null)" in
    zh*) title="WebTerm 没能启动" text="看看日志：" ;;
    *) title="WebTerm did not start" text="See the log: " ;;
  esac
  osascript -e "display alert \"$title\" message \"$text$ROOT/logs/webterm.log\""
fi
