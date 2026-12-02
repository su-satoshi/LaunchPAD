#!/bin/bash
# Builds LaunchPAD.app in /Applications (or ~/Applications): your logo, opens in its own window.
# The engine itself runs in the background (scripts/autostart-mac.sh); the app starts it if needed.
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)"
DEST="/Applications"
[[ -w "$DEST" ]] || { DEST="$HOME/Applications"; mkdir -p "$DEST"; }
APP="$DEST/LaunchPAD.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

# icon: 1024px PNG -> .icns
ICONSET="$(mktemp -d)/AppIcon.iconset"
mkdir -p "$ICONSET"
for s in 16 32 64 128 256 512; do
  sips -z $s $s "$DIR/scripts/AppIcon.png" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
  d=$((s * 2)); sips -z $d $d "$DIR/scripts/AppIcon.png" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns"

cat > "$APP/Contents/Info.plist" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>LaunchPAD</string>
  <key>CFBundleDisplayName</key><string>LaunchPAD</string>
  <key>CFBundleIdentifier</key><string>com.launchpad.app</string>
  <key>CFBundleVersion</key><string>2.0</string>
  <key>CFBundleShortVersionString</key><string>2.0</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>LaunchPAD</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PL

cat > "$APP/Contents/MacOS/LaunchPAD" <<SH
#!/bin/bash
# Make sure the engine is running, then open LaunchPAD in its own window.
DIR="$DIR"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
up() { curl -s -m 2 http://127.0.0.1:3000 >/dev/null && curl -s -m 2 http://127.0.0.1:8000/api/health >/dev/null; }
if ! up; then
  if launchctl list | grep -q com.launchpad.agent; then
    launchctl kickstart "gui/\$(id -u)/com.launchpad.agent" 2>/dev/null || true
  else
    mkdir -p "\$DIR/data"
    (cd "\$DIR" && nohup .venv/bin/launchpad start >> data/launchpad.log 2>&1 &)
  fi
  for i in \$(seq 1 240); do up && break; sleep 1; done
fi
if [[ -d "/Applications/Google Chrome.app" ]]; then
  open -na "Google Chrome" --args --app=http://localhost:3000 --user-data-dir="\$DIR/data/app-window" \
    --window-size=1440,920 --no-first-run --no-default-browser-check
else
  open "http://localhost:3000"
fi
SH
chmod +x "$APP/Contents/MacOS/LaunchPAD"
touch "$APP"
echo "Made $APP"
