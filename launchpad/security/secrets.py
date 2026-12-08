"""
Where secrets live: the macOS Keychain (encrypted, unlocked only by your Mac login).

Your Anthropic API key and Gmail app password are written to the login Keychain with the
built-in `security` tool. The value goes in through stdin, never on a command line where other
programs could see it. If the Keychain isn't available (not a Mac), it falls back to .env,
readable by you only. Values are never logged and never sent back to the website.
"""
from __future__ import annotations

import logging
import re
import shutil
import subprocess
import sys
import threading

from launchpad.security.envfile import PATTERNS, set_env  # noqa: F401 - PATTERNS used by the API

SERVICE = "LaunchPAD"
NAMES = ("ANTHROPIC_API_KEY", "GMAIL_APP_PASSWORD")
_cache: dict[str, str] = {}
_lock = threading.Lock()


def _keychain() -> str | None:
    return shutil.which("security") if sys.platform == "darwin" else None


def _quote(v: str) -> str:
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'


def get(name: str) -> str:
    with _lock:
        if name in _cache:
            return _cache[name]
        val = ""
        sec = _keychain()
        if sec:
            r = subprocess.run([sec, "find-generic-password", "-s", SERVICE, "-a", name, "-w"],  # noqa: S603
                               capture_output=True, text=True, timeout=10)
            val = r.stdout.strip() if r.returncode == 0 else ""
        _cache[name] = val
        return val


def put(name: str, value: str) -> str:
    """Save (or with "" delete) a secret. Returns where it went: 'keychain' or 'env'."""
    if name not in NAMES or (value and not PATTERNS[name].fullmatch(value)):
        raise ValueError(f"{name}: not a value LaunchPAD can save")
    sec = _keychain()
    with _lock:
        _cache.pop(name, None)
        if sec:
            subprocess.run([sec, "delete-generic-password", "-s", SERVICE, "-a", name],  # noqa: S603
                           capture_output=True, timeout=10)
            if value:
                cmd = f"add-generic-password -U -s {_quote(SERVICE)} -a {_quote(name)} -w {_quote(value)}\n"
                r = subprocess.run([sec, "-i"], input=cmd, capture_output=True, text=True, timeout=10)  # noqa: S603
                if r.returncode != 0:
                    raise RuntimeError("Couldn't save to the Keychain")
            set_env({name: ""})          # never also left in plain text
            return "keychain"
    set_env({name: value})
    return "env"


class Redact(logging.Filter):
    """Strip anything that looks like a key or app password out of log lines."""
    PAT = re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}")

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:
            return True
        clean = self.PAT.sub("sk-ant-[hidden]", msg)
        if clean != msg:
            record.msg, record.args = clean, ()
        return True


def install_log_redaction() -> None:
    f = Redact()
    for h in logging.getLogger().handlers:
        h.addFilter(f)
    logging.getLogger().addFilter(f)
