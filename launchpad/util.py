"""Small shared helpers: time, JSON from model replies, background tasks."""
from __future__ import annotations

import asyncio
import json
import re
from datetime import UTC, datetime
from typing import Any

from launchpad.config import get_settings


def utcnow() -> datetime:
    """Naive UTC timestamp (what the database stores)."""
    return datetime.now(UTC).replace(tzinfo=None)


def local_now() -> datetime:
    """Aware 'now' in your timezone (Melbourne by default)."""
    return datetime.now(get_settings().tz)


def to_local(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC).astimezone(get_settings().tz)


def to_utc_naive(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt
    return dt.astimezone(UTC).replace(tzinfo=None)


_FENCE_START = re.compile(r"^```(?:json)?\s*")
_FENCE_END = re.compile(r"\s*```$")


def parse_llm_json(text: str) -> Any:
    """Parse JSON from a model reply, tolerating ```json fences and leading prose."""
    raw = _FENCE_END.sub("", _FENCE_START.sub("", (text or "").strip()))
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        for open_c, close_c in (("[", "]"), ("{", "}")):
            start, end = raw.find(open_c), raw.rfind(close_c)
            if start != -1 and end > start:
                try:
                    return json.loads(raw[start:end + 1])
                except json.JSONDecodeError:
                    continue
        raise


_background: set[asyncio.Task] = set()


def spawn(coro) -> asyncio.Task:
    """Fire-and-forget a coroutine while keeping a reference (asyncio holds only weak ones)."""
    task = asyncio.create_task(coro)
    _background.add(task)
    task.add_done_callback(_background.discard)
    return task


def norm_text(text: str | None) -> str:
    return re.sub(r"[^a-z0-9+#]+", " ", (text or "").lower()).strip()
