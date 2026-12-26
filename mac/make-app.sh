#!/usr/bin/env bash
# 生成 mac/WebTerm.app（点它 = 跑 mac/launch.sh），并在桌面放一个快捷方式。
set -e
say() { case "${LC_ALL:-$LANG}" in zh*) echo "$1" ;; *) echo "$2" ;; esac; }
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$ROOT/mac/WebTerm.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>WebTerm</string>
  <key>CFBundleDisplayName</key><string>WebTerm</string>
  <key>CFBundleIdentifier</key><string>com.webterm.launcher</string>
  <key>CFBundleVersion</key><string>1.0</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>WebTerm</string>
  <key>CFBundleIconFile</key><string>icon</string>
  <key>LSUIElement</key><true/>
</dict>
</plist>
PLIST

cat > "$APP/Contents/MacOS/WebTerm" <<SH
#!/bin/bash
exec "$ROOT/mac/launch.sh"
SH
chmod +x "$APP/Contents/MacOS/WebTerm" "$ROOT/mac/launch.sh" "$ROOT/mac/autostart.sh"

# 图标：app/icon.png（1024×1024）→ icon.icns
ICONSET="$(mktemp -d)/icon.iconset"
mkdir -p "$ICONSET"
for s in 16 32 128 256 512; do
  sips -z $s $s "$ROOT/app/icon.png" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
  sips -z $((s * 2)) $((s * 2)) "$ROOT/app/icon.png" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/icon.icns"
rm -rf "$(dirname "$ICONSET")"
touch "$APP"

ln -sfn "$APP" "$HOME/Desktop/WebTerm"
echo "✓ $APP"
say "✓ 桌面快捷方式：~/Desktop/WebTerm" "✓ Shortcut on the desktop: ~/Desktop/WebTerm"
