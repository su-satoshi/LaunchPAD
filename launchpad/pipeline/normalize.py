"""
Turn a raw posting into comparable fields - all rule-based, no AI, no cost.

  company_key   "Amazon Web Services (AWS)", "AWS", "Amazon.com" -> "amazon"
  job_key       company + normalised title + city, so the same ad found on
                three boards is stored once
  pay           "$35 - $40 per hour", "$34.76/hr", "$70k-$80k + super" -> hourly estimate
  job_type      casual / part_time / full_time / contract / internship / graduate / volunteer
  category/lane from your categories (pipeline/prefs.py)
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from launchpad.util import norm_text

_COMPANY_SUFFIXES = re.compile(
    r"\b(pty|ltd|limited|inc|incorporated|llc|plc|corp|corporation|co|company|group|holdings|australia|"
    r"australian|aust|au|nz|the|services|service|international|global|enterprises|retail|stores?|"
    r"supermarkets?|careers|jobs|recruitment)\b")
# Brands that appear under several names. Extend as you notice duplicates.
_COMPANY_ALIASES = {
    "aws": "amazon", "amazon web": "amazon", "amazon com": "amazon", "amazon": "amazon",
    "woolies": "woolworths", "woolworths": "woolworths",
    "coles": "coles", "coles express": "coles",
    "jb hi fi": "jb hi fi", "jbhifi": "jb hi fi", "jb hifi": "jb hi fi",
    "telstra": "telstra", "kmart": "kmart", "target": "target", "bunnings": "bunnings",
    "officeworks": "officeworks", "aldi": "aldi", "big w": "big w",
    "deloitte": "deloitte", "ey": "ey", "ernst young": "ey", "pwc": "pwc", "kpmg": "kpmg",
}


def company_key(name: str | None) -> str:
    base = norm_text(name).replace("&", " ")
    base = re.sub(r"\([^)]*\)", " ", base)
    stripped = re.sub(r"\s+", " ", _COMPANY_SUFFIXES.sub(" ", base)).strip() or base.strip()
    for alias, key in _COMPANY_ALIASES.items():
        if stripped == alias or stripped.startswith(alias + " "):
            return key
    return stripped


_TITLE_NOISE = re.compile(r"\b(casual|part time|part-time|full time|full-time|fixed term|temporary|temp|"
                          r"contract|permanent|ongoing|immediate start|urgent|melbourne|vic|cbd|\d{4})\b")


def title_key(title: str | None) -> str:
    t = norm_text(title)
    return re.sub(r"\s+", " ", _TITLE_NOISE.sub(" ", t)).strip()


def city_key(location: str | None) -> str:
    loc = norm_text(location)
    return loc.split(" ")[0] if loc else ""


def job_key(company: str, title: str, location: str) -> str:
    raw = f"{company_key(company)}|{title_key(title)}|{city_key(location)}"
    return hashlib.sha1(raw.encode(), usedforsecurity=False).hexdigest()[:20]


# ── pay ──────────────────────────────────────────────────────────────────────

_NUM = r"\$\s?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d{1,2})?)\s*(k)?"
_RANGE = re.compile(_NUM + r"(?:\s*(?:-|–|to)\s*" + _NUM + r")?", re.I)
_HOURLY = re.compile(r"(?:per|an|/|p\.?)\s*h(?:ou)?r|hourly|p/h|ph\b", re.I)
_YEARLY = re.compile(r"(?:per|a|/|p\.?)\s*(?:annum|year|yr|a\b)|annual|p\.a|pa\b|salary|\+\s*super", re.I)


@dataclass
class Pay:
    min: float | None = None
    max: float | None = None
    period: str = ""          # hour | year
    hourly: float | None = None


def _num(n: str, k: str | None) -> float:
    v = float(n.replace(",", ""))
    return v * 1000 if k else v


def parse_pay(text: str | None, hours_per_year: float = 1976) -> Pay:
    """Best-effort pay extraction. Returns Pay() when nothing confident is found."""
    if not text:
        return Pay()
    for m in _RANGE.finditer(text):
        lo = _num(m.group(1), m.group(2))
        hi = _num(m.group(3), m.group(4) or m.group(2)) if m.group(3) else lo
        if hi < lo:
            lo, hi = hi, lo
        window = text[max(0, m.start() - 40): m.end() + 40]
        period = ""
        if _HOURLY.search(window) or (15 <= lo <= 200 and hi <= 250):
            period = "hour"
        elif _YEARLY.search(window) or lo >= 20_000:
            period = "year"
        if period == "hour" and 15 <= lo <= 250:
            return Pay(lo, hi, "hour", round(lo, 2))
        if period == "year" and 20_000 <= lo <= 500_000:
            return Pay(lo, hi, "year", round(lo / hours_per_year, 2))
    return Pay()


# ── job type ─────────────────────────────────────────────────────────────────

_TYPES = [
    ("volunteer", re.compile(r"\bvolunteer(?:ing)?\b|\bpro bono\b|\bunpaid\b", re.I)),
    ("internship", re.compile(r"\bintern(?:ship)?s?\b|\bvacation(?:er)? program\b|\bwork placement\b", re.I)),
    ("graduate", re.compile(r"\bgraduate(?: program| programme| role| position)?\b|\bgrad program\b", re.I)),
    ("casual", re.compile(r"\bcasual\b", re.I)),
    ("part_time", re.compile(r"\bpart[\s-]?time\b|\bparttime\b", re.I)),
    ("contract", re.compile(r"\bcontract\b|\bfixed[\s-]term\b|\btemporary\b|\btemp\b", re.I)),
    ("full_time", re.compile(r"\bfull[\s-]?time\b|\bfulltime\b|\bpermanent\b", re.I)),
]


def detect_job_type(title: str, hint: str = "", description: str = "") -> str:
    """Title and the board's own label win over the description (descriptions mention everything)."""
    for source in (f"{title} {hint}", description[:1500]):
        for name, rx in _TYPES:
            if rx.search(source or ""):
                return name
    return ""


# ── category / lane ──────────────────────────────────────────────────────────

def _stem(word: str) -> str:
    """Fold simple English endings so 'pickers' meets 'picker' and 'packing' meets 'packer'."""
    for suf, rep in (("ies", "y"), ("ing", ""), ("ers", ""), ("er", ""), ("es", ""), ("s", "")):
        if len(word) > len(suf) + 2 and word.endswith(suf):
            return word[: -len(suf)] + rep
    return word


def _has_phrase(text: str, phrase: str) -> bool:
    """Whole-word phrase match, forgiving plurals and -er/-ing forms (picker, pickers, picking)."""
    p = norm_text(phrase)
    if not p:
        return False
    if re.search(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", text):
        return True
    pw, tw = [_stem(w) for w in p.split()], [_stem(w) for w in text.split()]
    n = len(pw)
    return any(tw[i:i + n] == pw for i in range(len(tw) - n + 1))


def classify(title: str, prefs: dict, description: str = "") -> tuple[str, str, bool]:
    """Return (category_key, lane, is_it). Title decides; '' if nothing matches."""
    from launchpad.pipeline.prefs import enabled_categories
    t = norm_text(title)
    for cat in enabled_categories(prefs):          # enabled groups whose lane is switched on; first match wins
        if any(_has_phrase(t, phrase) for phrase in cat.get("titles", [])):
            return cat["key"], cat["lane"], cat["lane"] == "coach"
    return "", "", False


def location_ok(location: str, prefs: dict, remote: bool = False) -> bool:
    loc = norm_text(location)
    if not loc:
        return True                    # unknown: let scoring look at the ad
    if remote or "remote" in loc or "work from home" in loc or "anywhere" in loc:
        return bool(prefs.get("remote_ok", True))
    return any(_has_phrase(loc, place) for place in prefs.get("locations", []))
