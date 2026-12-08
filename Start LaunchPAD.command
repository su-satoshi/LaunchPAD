#!/bin/bash
# The only file you need: double-click it. The first time it installs everything (a few minutes),
# then it starts LaunchPAD and opens it in your browser. Keep this window open while you use it;
# close it to stop. Your API key and Gmail are added in the website, not here.
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
say() { printf "\n\033[1m%s\033[0m\n" "$1"; }
fail() { printf "\n\033[31m%s\033[0m\n" "$1"; read -r -p "Press Return to close"; exit 1; }

# Remove the old background starter and app wrapper from earlier versions (macOS blocked them).
PLIST="$HOME/Library/LaunchAgents/com.launchpad.agent.plist"
if [[ -f "$PLIST" ]]; then launchctl unload "$PLIST" 2>/dev/null || true; rm -f "$PLIST"; fi
for APP in /Applications/LaunchPAD.app "$HOME/Applications/LaunchPAD.app"; do [[ -d "$APP" ]] && rm -rf "$APP"; done

# ── install or update (only when needed) ─────────────────────────────────────
if [[ ! -x .venv/bin/launchpad || pyproject.toml -nt .venv/.installed ]]; then
  say "Setting up LaunchPAD (first run or after an update, a few minutes)..."
  if ! command -v uv >/dev/null 2>&1; then
    echo "Installing uv (Python manager)..."
    if command -v brew >/dev/null 2>&1; then brew install uv || fail "Couldn't install uv."
    else curl -LsSf https://astral.sh/uv/install.sh | sh || fail "Couldn't install uv."; export PATH="$HOME/.local/bin:$PATH"; fi
  fi
  if ! command -v npm >/dev/null 2>&1; then
    if command -v brew >/dev/null 2>&1; then echo "Installing Node.js..."; brew install node || fail "Couldn't install Node.js."
    else fail "Node.js is needed. Install it from https://nodejs.org, then double-click this file again."; fi
  fi
  [[ -d "/Applications/Google Chrome.app" ]] || echo "Note: install Google Chrome. LaunchPAD applies through its own Chrome window."
  echo "Installing Python packages..."
  uv venv -q -p 3.12 .venv && uv pip install -q -p .venv/bin/python -e . || fail "Python packages failed to install. Scroll up for the reason."
  [[ -f .env ]] || cp .env.example .env
  chmod 600 .env
  .venv/bin/launchpad setup >/dev/null 2>&1 || true
  touch .venv/.installed
fi
chmod 600 .env 2>/dev/null

# Stop anything left over on LaunchPAD's ports
for PORT in 3000 8000; do
  PIDS=$(lsof -ti tcp:$PORT 2>/dev/null)
  [[ -n "$PIDS" ]] && kill $PIDS 2>/dev/null && sleep 1
done

say "Starting LaunchPAD. It opens in your browser when it's ready."
echo "Keep this window open while you use it. Close it (or press Ctrl+C) to stop."
( for i in $(seq 1 600); do
    curl -s -m 2 -o /dev/null http://127.0.0.1:3000 && curl -s -m 2 -o /dev/null http://127.0.0.1:8000/api/health && { open "http://localhost:3000"; exit 0; }
    sleep 1
  done
  echo "LaunchPAD didn't start within 10 minutes. Scroll up in this window for the error." ) &
.venv/bin/launchpad start
