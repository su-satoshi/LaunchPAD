#!/bin/bash
# Double-click to start LaunchPAD. Close this window (or press Ctrl+C) to stop it.
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
if [[ ! -x .venv/bin/launchpad ]]; then
  echo "Run 'Install LaunchPAD.command' first."; read -r -p "Press Return to close"; exit 1
fi
# Rebuild the website if its code changed since the last build (after an update)
if [[ -f dashboard/.next/BUILD_ID ]] && [[ -n "$(find dashboard/src dashboard/public dashboard/tailwind.config.ts -newer dashboard/.next/BUILD_ID 2>/dev/null | head -1)" ]]; then
  echo "Website changed since the last build - rebuilding (about a minute)..."
  (cd dashboard && npm install --no-fund --no-audit --silent && npm run build >/dev/null)
fi
( sleep 10; open "http://localhost:3000" ) &
.venv/bin/launchpad start
