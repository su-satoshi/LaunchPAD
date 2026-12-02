#!/bin/bash
# Double-click to install LaunchPAD on this Mac. Safe to run again.
cd "$(dirname "$0")"
set -e
echo "== LaunchPAD setup =="

# Homebrew tools live here on Apple silicon
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

if ! command -v uv >/dev/null 2>&1; then
  echo "Installing uv (Python manager)..."
  if command -v brew >/dev/null 2>&1; then brew install uv; else curl -LsSf https://astral.sh/uv/install.sh | sh; export PATH="$HOME/.local/bin:$PATH"; fi
fi
if ! command -v npm >/dev/null 2>&1; then
  if command -v brew >/dev/null 2>&1; then echo "Installing Node.js..."; brew install node
  else echo "Node.js is needed. Install it from https://nodejs.org then run this again."; read -r -p "Press Return to close"; exit 1; fi
fi
[[ -d "/Applications/Google Chrome.app" ]] || echo "Note: install Google Chrome - LaunchPAD applies through its own Chrome profile."

echo "Installing Python packages..."
uv venv -q -p 3.12 .venv
uv pip install -q -p .venv/bin/python -e .

if [[ ! -f .env ]]; then
  cp .env.example .env
fi
chmod 600 .env
if grep -q "^ANTHROPIC_API_KEY=sk-ant-\.\.\.$" .env || ! grep -q "^ANTHROPIC_API_KEY=sk-ant-" .env; then
  echo
  echo "Paste your Anthropic API key (starts with sk-ant-). It's saved only in .env on this Mac."
  echo "Typing is hidden. Press Return when done, or just Return to add it later."
  read -r -s KEY
  if [[ "$KEY" == sk-ant-* ]]; then
    /usr/bin/sed -i '' "s|^ANTHROPIC_API_KEY=.*|ANTHROPIC_API_KEY=${KEY}|" .env
    echo "Saved."
  else
    echo "Skipped. Add it to .env later (ANTHROPIC_API_KEY=...)."
  fi
  unset KEY
fi

echo "Installing and building the website (a few minutes the first time)..."
(cd dashboard && npm install --no-fund --no-audit --silent && npm run build >/dev/null)
.venv/bin/launchpad setup || true

echo "Making the LaunchPAD app and starting it in the background (and at every login)..."
./scripts/autostart-mac.sh
./scripts/make-mac-app.sh
echo
echo "Done. Open LaunchPAD from Applications (or Launchpad / Spotlight). Drag it to the Dock to keep it there."
open -a LaunchPAD 2>/dev/null || open "$HOME/Applications/LaunchPAD.app" 2>/dev/null || true
read -r -p "Press Return to close"
