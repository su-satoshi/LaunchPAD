#!/bin/bash
# One-time setup on macOS. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v uv >/dev/null 2>&1; then
  if command -v brew >/dev/null 2>&1; then brew install uv; else
    echo "Install uv first:  brew install uv   (or see https://docs.astral.sh/uv/)"; exit 1; fi
fi
if ! command -v npm >/dev/null 2>&1; then
  echo "Node.js is needed for the website:  brew install node"; exit 1
fi
if [[ ! -d "/Applications/Google Chrome.app" ]]; then
  echo "Note: install Google Chrome - LaunchPAD uses its own Chrome profile for applying."
fi

uv venv -q -p 3.12 .venv
uv pip install -q -p .venv/bin/python -e .
[[ -f .env ]] || { cp .env.example .env; echo "Created .env - add your ANTHROPIC_API_KEY to it."; }
chmod 600 .env
(cd dashboard && npm install --no-fund --no-audit --silent && npm run build >/dev/null)
.venv/bin/launchpad setup
echo
echo "Done. Start LaunchPAD with:   .venv/bin/launchpad start"
echo "Then open http://localhost:3000 and follow 'Get started'."
