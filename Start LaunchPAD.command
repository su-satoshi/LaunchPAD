#!/bin/bash
# Double-click to start LaunchPAD. Close this window (or press Ctrl+C) to stop it.
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
if [[ ! -x .venv/bin/launchpad ]]; then
  echo "Run 'Install LaunchPAD.command' first."; read -r -p "Press Return to close"; exit 1
fi
( sleep 8; open "http://localhost:3000" ) &
.venv/bin/launchpad start
