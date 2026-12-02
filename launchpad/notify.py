"""
Phone alerts through ntfy (https://ntfy.sh or your self-hosted server).

Set NTFY_URL to a topic URL only you know (e.g. https://ntfy.sh/launchpad-<random>),
install the ntfy app and subscribe to the same topic. Alerts are best-effort: a
failed alert never stops the work.
"""
from __future__ import annotations

import logging

import httpx

from launchpad.config import get_settings
from launchpad.security.urls import one_line, safe_http_url

logger = logging.getLogger(__name__)


def notify(title: str, message: str, *, priority: str = "default", click: str | None = None,
           tags: str | None = None) -> bool:
    url = safe_http_url(get_settings().ntfy_url)
    if not url:
        logger.info(f"[alert] {title}: {message}")
        return False
    headers = {"Title": one_line(title, 120).encode("ascii", "ignore").decode() or "LaunchPAD",
               "Priority": priority}
    if click and safe_http_url(click):
        headers["Click"] = click
    if tags:
        headers["Tags"] = one_line(tags, 60)
    try:
        httpx.post(url, content=message.encode("utf-8")[:4000], headers=headers, timeout=10)
        return True
    except Exception as e:
        logger.warning(f"ntfy alert failed: {e}")
        return False
