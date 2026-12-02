"""
Free, rule-based reading of a job ad.

  years_required()  the experience an ad *requires* (adapted from career-ops' jd-years.mjs,
                    MIT): only "required" overall mentions count, the lowest one gates,
                    preferred / skill-specific / degree-length figures are ignored.
                    A wrong drop hides a real job, so anything unclear is kept.
  closed_reason()   whether a posting page says it's closed (patterns adapted from
                    career-ops' liveness-core.mjs, English subset, plus v1's list).
"""
from __future__ import annotations

import re

_WORDNUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
            "ten": 10}
_NUM = r"(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)"
_YEARS = re.compile(
    rf"(?:at least|minimum(?: of)?|min\.?|over|more than)?\s*{_NUM}(?:\s*\(\d+\))?\s*(?:\+|plus)?"
    rf"(?:\s*(?:-|–|to)\s*{_NUM})?\s*\+?\s*(?:years?|yrs?)(?:'|’)?\s+(?:of\s+)?([a-z ]{{0,40}})", re.I)
_PREFERRED = re.compile(r"prefer|desirabl|nice to have|a plus|bonus|advantage|ideally|highly regarded", re.I)
_NOT_EXPERIENCE = re.compile(r"\b(?:old|age|aged|degree|course|contract|tenure|vesting|history|anniversary|"
                             r"warranty|in business|established)\b", re.I)


def _n(s: str | None) -> int | None:
    if not s:
        return None
    s = s.lower()
    return int(s) if s.isdigit() else _WORDNUM.get(s)


def years_required(text: str) -> int | None:
    """Lowest clearly *required* overall years of experience, or None."""
    floors: list[int] = []
    for sentence in re.split(r"(?<=[.!?;•\n])\s+", text or ""):
        if _PREFERRED.search(sentence) or _NOT_EXPERIENCE.search(sentence):
            continue
        for m in _YEARS.finditer(sentence):
            lo = _n(m.group(1))
            after = (m.group(3) or "").lower()
            if lo is None or lo > 30:
                continue
            if not re.match(r"(?:[a-z]+ ){0,3}?(?:experience|exp\b|working|work)|in an? |in the |as an? ", after):
                continue
            if re.search(r"experience (?:with|using)\b", after):
                continue                      # skill-specific ("5 years of experience with Python")
            floors.append(lo)
    return min(floors) if floors else None


_CLOSED = [re.compile(p, re.I) for p in (
    r"job (?:is )?no longer available", r"job.{0,20}no longer open", r"this job has expired",
    r"job posting has expired", r"no longer accepting applications", r"this (?:position|role|job) (?:is )?no longer",
    r"this (?:job|role|position)(?: listing)? is closed\b(?!-)", r"job (?:listing )?not found",
    r"sorry,? this job was removed", r"can't view this job because it's not available",
    r"the page you are looking for doesn.t exist",
    r"the job you(?:'re| are) (?:looking|searching) for (?:may |might |could )?(?:have |has )?closed",
    r"applications?\s+(?:(?:have|are|is)\s+)?closed(?!\s*\?)",
    r"(?<!\bbe\s)closed on \d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)",
    r"\b(?:job|position|role|posting|vacancy|listing)\b.{0,60}?has been filled\b(?!\s+out)",
    r"position (?:has been )?filled", r"this job is closed", r"we couldn.t find (?:that|this) job",
    r"this job ad (?:has )?expired", r"this (?:job|ad) is no longer advertised",
)]


def closed_reason(page_text: str) -> str | None:
    text = (page_text or "")[:200_000]
    for rx in _CLOSED:
        m = rx.search(text)
        if m:
            return f'page says "{m.group(0)[:80]}"'
    return None
