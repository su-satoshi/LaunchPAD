#!/bin/bash
# Double-click to run LaunchPAD. Keep this window open while you use it; close it to stop everything.
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"

# Remove the old background starter and app wrapper (macOS blocks them from the Desktop folder).
PLIST="$HOME/Library/LaunchAgents/com.launchpad.agent.plist"
if [[ -f "$PLIST" ]]; then
  launchctl unload "$PLIST" 2>/dev/null || true
  rm -f "$PLIST"
  echo "Removed the old background starter."
fi
for APP in /Applications/LaunchPAD.app "$HOME/Applications/LaunchPAD.app"; do
  [[ -d "$APP" ]] && rm -rf "$APP" && echo "Removed the old LaunchPAD app."
done

[[ -x .venv/bin/launchpad ]] || { echo "Run 'Install LaunchPAD.command' first."; read -r -p "Press Return to close"; exit 1; }

# Stop anything left over on LaunchPAD's ports
for PORT in 3000 8000; do
  PIDS=$(lsof -ti tcp:$PORT 2>/dev/null)
  [[ -n "$PIDS" ]] && kill $PIDS 2>/dev/null && sleep 1
done

echo
echo "Starting LaunchPAD. The website opens in your browser when it's ready."
echo "Keep this window open while you use it. Close it (or press Ctrl+C) to stop."
echo
( for i in $(seq 1 300); do
    curl -s -m 2 -o /dev/null http://127.0.0.1:3000 && curl -s -m 2 -o /dev/null http://127.0.0.1:8000/api/health && { open "http://localhost:3000"; exit 0; }
    sleep 1
  done
  echo "LaunchPAD didn't start within 5 minutes. Scroll up in this window for the error." ) &
.venv/bin/launchpad start
