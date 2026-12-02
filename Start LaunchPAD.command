#!/bin/bash
# Opens LaunchPAD. Normally you just use the LaunchPAD app in Applications; this does the same.
cd "$(dirname "$0")"
if [[ -d /Applications/LaunchPAD.app || -d "$HOME/Applications/LaunchPAD.app" ]]; then
  open -a LaunchPAD; exit 0
fi
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
[[ -x .venv/bin/launchpad ]] || { echo "Run 'Install LaunchPAD.command' first."; read -r -p "Press Return to close"; exit 1; }
( sleep 12; open "http://localhost:3000" ) &
.venv/bin/launchpad start
