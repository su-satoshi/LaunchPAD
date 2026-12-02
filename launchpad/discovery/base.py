"""The shape every source returns, and the shared HTTP client."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import httpx

USER_AGENT = "LaunchPAD/2.0 (personal job search; self-hosted)"


@dataclass
class RawJob:
    title: str
    company: str
    url: str
    location: str = ""
    description: str = ""          # HTML or text; cleaned later by posting_guard
    posted_at: datetime | None = None
    job_type_hint: str = ""
    pay_text: str = ""
    apply_url: str = ""
    ats: str = ""
    company_site: str = ""         # employer website when the board gives it
    remote: bool = False
    detail_ref: dict = field(default_factory=dict)   # how to fetch the full ad later


def http_client(timeout: float = 20.0) -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=timeout, follow_redirects=True,
                             headers={"User-Agent": USER_AGENT, "Accept": "application/json, text/html"})
