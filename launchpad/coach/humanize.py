"""
Humanizer: every piece of application writing (resume summary and bullets, cover letters,
emails, follow-ups, referral notes, forum posts and replies) goes through it by default.

Built on blader/humanizer (MIT, (c) 2025 Siqi Chen - https://github.com/blader/humanizer),
vendored in coach/humanizer/SKILL.md and used two ways:

  1. its rules are part of every writing prompt, so drafts start clean;
  2. a cheap rule check looks for the tells it lists (staged contrasts, dashes everywhere,
     stock AI words, chatbot residue, sales language, bold labels, curly quotes ...). When any
     survive, Sonnet rewrites the text with the full SKILL.md as a cached system prompt, in
     "embedded mode" (final text only), keeping every fact, name, number and date.

If you paste a writing sample in Settings -> Profile, the rewrite matches your voice
(the skill says a sample overrides its own patterns).

HUMANIZE=false in .env turns the rewrite pass off (the prompt rules stay).
"""
from __future__ import annotations

import json
import logging
import os
import re
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger(__name__)
SKILL_PATH = Path(__file__).parent / "humanizer" / "SKILL.md"

# Short version that goes into every writing prompt.
PROMPT_RULES = """Write like a person, not a chatbot (humanizer rules):
- State things directly. No "not X but Y" contrasts, no one-line dramatic closers, no staged run-ups, no sayings.
- No forced groups of three, no repeated sentence openings, no dashes as connectors (use commas or full stops),
  no stacked qualifiers, no hyphenated-pair habits.
- No stock AI words: actually, additionally, align with, bolster, crucial, delve, enhance, garner, highlight (verb),
  interplay, intricate, key (adjective), landscape, meticulous, pivotal, robust, showcase, tapestry, testament,
  underscore, valuable, vibrant, passionate, thrilled, excited to, leverage, seamless, cutting-edge, dynamic.
- No inflated significance, sales language or borrowed authority. Plain verbs; is/are/has are fine.
- No bold, no decorative headings, straight quotes only, no chatbot wrappers ("I hope this finds you well",
  "Certainly", "let me know if"), no notes about the text itself.
- Vary sentence length. Keep specific, true details; they carry the voice."""

_STOCK = re.compile(r"\b(?:delve|delving|tapestry|testament|pivotal|underscores?|showcas(?:e|es|ing)|meticulous(?:ly)?|"
                    r"intricate|intricacies|interplay|garner(?:ed)?|bolster(?:ed)?|vibrant|enduring|crucial|"
                    r"seamless(?:ly)?|cutting[- ]edge|leverag(?:e|ing)|synerg(?:y|ies)|passionate|thrilled|"
                    r"excited to|dynamic|fast[- ]paced|landscape|align(?:s|ed)? with|enhanc(?:e|es|ing)|"
                    r"additionally|furthermore|moreover|in today's|ever[- ]evolving|game[- ]changer|"
                    r"hit the ground running|team player|go[- ]getter|results[- ]driven|detail[- ]oriented)\b", re.I)
_CONTRAST = re.compile(r"\bnot (?:just|only|merely)\b[^.]{0,80}\bbut\b|\bit'?s not\b[^.]{0,60}[,;] it'?s\b|"
                       r"\bisn'?t (?:just|only)\b[^.]{0,60}\b(?:it'?s|but)\b", re.I)
_RESIDUE = re.compile(r"\bI hope (?:this|you)|\bhope this (?:message|email) finds\b|\bcertainly[!,]|"
                      r"\bgreat question\b|\bhere(?: is|'s) (?:a|an|the|my)\b|\bfeel free to\b|"
                      r"\bdon'?t hesitate to\b|\bplease let me know if\b|\bas an ai\b", re.I)
_DASH = re.compile(r"\s[—–-]{1,2}\s|—|--")
_BOLD = re.compile(r"\*\*[^*]+\*\*|__[^_]+__")
_CURLY = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})


def enabled() -> bool:
    return os.getenv("HUMANIZE", "true").strip().lower() not in ("0", "false", "no", "off")


def tells(text: str) -> list[str]:
    """Humanizer tells found by rule (a subset of the skill's 26 patterns, the ones a regex can see)."""
    t = text or ""
    found = []
    words = sorted({m.group(0).lower() for m in _STOCK.finditer(t)})
    if words:
        found.append("stock AI words: " + ", ".join(words[:8]))
    if _CONTRAST.search(t):
        found.append("not-X-but-Y contrast")
    if _RESIDUE.search(t):
        found.append("chatbot residue")
    dashes = len(_DASH.findall(t))
    if dashes >= 2 or (dashes == 1 and len(t) < 600):
        found.append("dashes as connectors")
    if _BOLD.search(t):
        found.append("bold as decoration")
    if t.count("!") >= 2:
        found.append("exclamation marks")
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", t) if s.strip()]
    openers = [s.split()[0].lower() for s in sentences if s.split()]
    if len(openers) >= 4 and max(openers.count(o) for o in set(openers)) >= max(3, len(openers) // 2):
        found.append("repeated sentence openings")
    return found


def clean_punctuation(text: str) -> str:
    """Always-on, free fixes: straight quotes, no double dashes."""
    t = (text or "").translate(_CURLY)
    t = re.sub(r"\s*--\s*", ", ", t)
    return t


@lru_cache(maxsize=1)
def _skill() -> str:
    raw = SKILL_PATH.read_text(encoding="utf-8")
    return re.sub(r"^---.*?---\s*", "", raw, flags=re.S)   # drop YAML front matter


REWRITE = """Use the humanizer skill in embedded mode on the {kind} below: return only the final text.
It is part of a job application written by the candidate about themselves, so it must stay first person (or resume
bullet style), keep every fact, employer, number, date, skill and claim exactly, add nothing new, and stay within
about 15% of its current length. Tells already detected: {found}.
{voice}
Return JSON: {{"items": ["...", ...]}} with exactly {n} items, in the same order as the input items.

INPUT ITEMS:
{items}"""


def humanize_many(texts: list[str], kind: str, voice_sample: str = "") -> list[str]:
    """Humanize several related texts in one call (e.g. a resume's bullets). Same count, same order."""
    cleaned = [clean_punctuation(t) for t in texts]
    if not enabled() or not cleaned:
        return cleaned
    found = sorted({x for t in cleaned for x in tells(t)})
    if not found:
        return cleaned
    from launchpad.ai import ask_json
    voice = (f"Match the candidate's own voice from this writing sample (it overrides the patterns):\n"
             f"<SAMPLE>\n{voice_sample[:3000]}\n</SAMPLE>") if voice_sample.strip() else ""
    try:
        data = ask_json("humanize", REWRITE.format(kind=kind, found="; ".join(found), voice=voice, n=len(cleaned),
                                                   items=json.dumps(cleaned, ensure_ascii=False)),
                        tier="write", system="You edit job-application text. Follow the humanizer skill below.",
                        cached_context=_skill(), max_tokens=max(800, sum(len(t) for t in cleaned) // 2 + 600),
                        temperature=0.4)
        items = data.get("items") if isinstance(data, dict) else None
        if isinstance(items, list) and len(items) == len(cleaned) and all(isinstance(i, str) and i.strip()
                                                                          for i in items):
            return [clean_punctuation(i.strip()) for i in items]
        logger.warning("humanizer returned a different shape - keeping the original text")
    except Exception as e:
        logger.warning(f"humanizer pass skipped: {e}")
    return cleaned


def humanize(text: str, kind: str, voice_sample: str = "") -> str:
    return humanize_many([text], kind, voice_sample)[0]
