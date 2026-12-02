"""
URL safety (ported from v1).

Everything the agents scrape is untrusted. These helpers stop it becoming:
  - stored XSS in the dashboard (javascript:/data: links),
  - SSRF (the backend fetching localhost / LAN / cloud-metadata addresses),
  - credential leaks (typing a password into a look-alike domain).
"""
from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from collections.abc import Iterable
from typing import Any
from urllib.parse import urlsplit


def safe_http_url(url: Any) -> str | None:
    """Return the URL if it's a plain http(s) URL with a host, else None."""
    if not isinstance(url, str):
        return None
    url = url.strip()
    if not url or len(url) > 2048 or any(c in url for c in "\r\n\t\x00"):
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        return None
    return url


def hostname(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""


def host_matches(url: str, domains: Iterable[str]) -> bool:
    """True if the URL's host is one of `domains` or a subdomain of one (no substring tricks)."""
    host = hostname(url)
    return bool(host) and any(host == d or host.endswith("." + d) for d in domains)


def _ip_is_public(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return not (addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_multicast
                or addr.is_reserved or addr.is_unspecified)


async def is_public_url(url: str) -> bool:
    """SSRF guard: True only for http(s) URLs whose host resolves exclusively to public IPs."""
    if not safe_http_url(url):
        return False
    host = hostname(url)
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        return False
    try:
        ipaddress.ip_address(host)
        return _ip_is_public(host)
    except ValueError:
        pass
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        return False
    ips = {info[4][0] for info in infos}
    return bool(ips) and all(_ip_is_public(ip) for ip in ips)


_CRLF = re.compile(r"[\r\n]+")


def one_line(value: Any, max_len: int = 500) -> str:
    """Strip CR/LF so user or model text can't inject extra email headers."""
    return _CRLF.sub(" ", str(value or "")).strip()[:max_len]


_EMAIL = re.compile(r"^[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def valid_email(addr: str | None) -> bool:
    return bool(addr) and len(addr) <= 254 and _EMAIL.match(addr.strip()) is not None
