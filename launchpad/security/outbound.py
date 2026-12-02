"""
Checks on what LaunchPAD sends out by itself, because what it writes is shaped by third-party text
(job ads, hiring posts, replies) that can carry instructions aimed at the AI.

  reply_problems(text, profile)    a social reply must not publish contact details or links that aren't
                                   yours, must stay short, and must not echo instructions. Autopilot only
                                   posts replies with no problems; the rest wait for you, with the reason.
  email_matches_employer(email, company, known_domains)
                                   an application email goes out by itself only when the address plausibly
                                   belongs to the employer (not a free-mail or unrelated domain).
"""
from __future__ import annotations

import re

from launchpad.security.posting_guard import _INSTRUCTION
from launchpad.security.urls import hostname

_PHONE = re.compile(r"(?:\+?61|\b0)[\s-]?[2-478](?:[\s-]?\d){8}\b|\+\d[\d\s-]{8,}\d")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_URL = re.compile(r"(?:https?://|www\.)[^\s)]+", re.I)
FREE_MAIL = ("gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com", "live.com", "bigpond.com",
             "proton.me", "protonmail.com", "gmx.com", "mail.com", "aol.com")


def _own_links(profile: dict) -> set[str]:
    links = profile.get("links") or {}
    return {hostname(v if str(v).startswith("http") else f"https://{v}") for v in links.values() if v}


def reply_problems(text: str, profile: dict, max_chars: int = 900) -> list[str]:
    problems: list[str] = []
    if len(text) > max_chars:
        problems.append("longer than a normal reply")
    if _PHONE.search(text):
        problems.append("contains a phone number")
    own_email = (profile.get("email") or "").lower()
    for e in _EMAIL.findall(text):
        if e.lower() != own_email:
            problems.append(f"contains an email address that isn't yours ({e})")
    if own_email and own_email in text.lower():
        problems.append("contains your email address (share it in a DM instead)")
    own = _own_links(profile)
    for u in _URL.findall(text):
        h = hostname(u if u.lower().startswith("http") else f"https://{u}")
        if h not in own:
            problems.append(f"contains a link that isn't one of yours ({h or u[:40]})")
    if _INSTRUCTION.search(text):
        problems.append("repeats an instruction aimed at an AI")
    for k in ("address", "date of birth", "passport", "licence number", "tax file", "bank"):
        if re.search(rf"\b{k}\b", text, re.I):
            problems.append(f"mentions '{k}'")
    return problems


def _registrable(domain: str) -> str:
    parts = domain.lower().strip(".").split(".")
    if len(parts) >= 3 and parts[-2] in ("com", "net", "org", "gov", "edu", "asn", "id") and len(parts[-1]) == 2:
        return parts[-3]
    return parts[-2] if len(parts) >= 2 else domain


def email_matches_employer(email: str, company: str, known_domains: list[str] | None = None) -> bool:
    domain = email.rsplit("@", 1)[-1].lower()
    if domain in FREE_MAIL:
        return False
    reg = _registrable(domain)
    if any(_registrable(d) == reg for d in (known_domains or []) if d):
        return True
    words = [w for w in re.findall(r"[a-z0-9]+", company.lower()) if len(w) >= 3
             and w not in ("pty", "ltd", "limited", "group", "australia", "the", "and", "company", "services")]
    joined = "".join(re.findall(r"[a-z0-9]+", company.lower()))
    return bool(reg) and (reg in joined or any(w in reg for w in words))
