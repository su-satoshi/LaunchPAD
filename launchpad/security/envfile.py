"""
Save a setting into .env from the website (your API key, Gmail app password).

Values are checked against a strict pattern first, so nothing can add extra lines or settings
to the file. The file is rewritten in one step and stays readable by you only (0600).
Values are never sent back to the website after saving.
"""
from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

ENV = Path(".env")

# What each key may hold. Anything else is refused.
PATTERNS = {
    "ANTHROPIC_API_KEY": re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,300}"),
    "GMAIL_ADDRESS": re.compile(r"[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9.\-]{1,190}\.[A-Za-z]{2,24}"),
    "GMAIL_APP_PASSWORD": re.compile(r"[a-z]{16}"),
    "GMAIL_FROM_ADDRESS": re.compile(r"[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9.\-]{1,190}\.[A-Za-z]{2,24}"),
    "NTFY_URL": re.compile(r"https://[A-Za-z0-9.\-]{1,190}(:\d{2,5})?/[A-Za-z0-9_\-]{6,64}"),
}


def valid(key: str, value: str) -> bool:
    p = PATTERNS.get(key)
    return value == "" or bool(p and p.fullmatch(value))


def set_env(updates: dict[str, str], path: Path | None = None) -> None:
    """Set (or clear, with "") keys in .env, keeping every other line as it was."""
    path = path or ENV
    for k, v in updates.items():
        if k not in PATTERNS or not valid(k, v):
            raise ValueError(f"{k}: not a value LaunchPAD can save")
    lines = path.read_text().splitlines() if path.exists() else []
    seen = set()
    out = []
    for line in lines:
        name = line.split("=", 1)[0].strip()
        if name in updates:
            if name not in seen:
                out.append(f"{name}={updates[name]}")
                seen.add(name)
            continue
        out.append(line)
    out += [f"{k}={v}" for k, v in updates.items() if k not in seen]
    fd, tmp = tempfile.mkstemp(dir=str(path.resolve().parent), prefix=".env.")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write("\n".join(out) + "\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    os.chmod(path, 0o600)
    for k in updates:                       # a value set in the process environment would win over .env
        os.environ.pop(k, None)
