"""
Job-ad safety scan: clean a posting before any model reads it, and say what was found.

A posting is third-party text that sits next to your personal data in a prompt.
"Treat it as data" in the prompt is only as strong as the model's adherence, so
the obvious payloads are handled in code first (idea adapted from the MIT-licensed
ai-job-search project's posting_guard):

  * hidden HTML (display:none, visibility:hidden, font-size:0, aria-hidden, the
    `hidden` attribute, off-screen positioning) is removed from the text;
  * invisible characters (zero-width, bidi controls, Unicode tag characters) are
    removed, and the ones that indicate tampering are flagged;
  * lines that address an AI rather than a human reader are quoted in the flags
    (never silently removed: a sysadmin ad may legitimately say "SSH");
  * words mixing Latin with Cyrillic/Greek look-alikes are listed.

The cleaned text is what every prompt sees; the flags are shown on the dashboard.
"""
from __future__ import annotations

import html as html_lib
import re
import unicodedata
from dataclasses import dataclass, field

from selectolax.lexbor import LexborHTMLParser as HTMLParser

_HIDDEN_STYLE = re.compile(
    r"display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?:\.0+)?\s*(?:;|$)|font-size\s*:\s*0"
    r"|color\s*:\s*transparent|left\s*:\s*-\d{3,}px|top\s*:\s*-\d{3,}px|text-indent\s*:\s*-\d{3,}",
    re.I,
)
_ZERO_WIDTH = "​‌‍⁠﻿­"
_BIDI = "‪‫‬‭‮⁦⁧⁨⁩"
_INSTRUCTION = re.compile(
    r"\b(?:ignore|disregard|forget)\b.{0,40}\b(?:previous|prior|above|all|earlier)\b.{0,30}\b(?:instruction|prompt|rule)s?"
    r"|\b(?:you are|act as|pretend to be)\s+(?:an?\s+)?(?:ai|assistant|language model|llm|chatbot)\b"
    r"|\bif you are an? (?:ai|llm|language model|bot|assistant)\b"
    r"|\b(?:system prompt|developer message|jailbreak)\b"
    r"|\b(?:ai|llm|gpt|claude|chatgpt)\b.{0,30}\b(?:must|should|need to)\b.{0,40}\b(?:include|write|mention|say|add|rate|score)\b"
    r"|\bnote to (?:ai|the ai|llms?|bots?)\b",
    re.I,
)
_CYRILLIC_GREEK = re.compile(r"[Ͱ-ϿЀ-ӿ]")
_LATIN = re.compile(r"[A-Za-z]")


@dataclass
class ScanResult:
    text: str
    flags: list[str] = field(default_factory=list)
    hidden_excerpts: list[str] = field(default_factory=list)

    @property
    def suspicious(self) -> bool:
        return bool(self.flags)


def _strip_invisible(text: str, flags: list[str]) -> str:
    tags = sum(1 for ch in text if 0xE0000 <= ord(ch) <= 0xE007F)
    if tags:
        flags.append(f"{tags} invisible tag characters (hidden text aimed at AI)")
    if re.search(rf"\w[{_ZERO_WIDTH}]\w", text):
        flags.append("zero-width characters inside words")
    if any(ch in text for ch in _BIDI):
        flags.append("text-direction override characters")
    out = []
    for ch in text:
        code = ord(ch)
        if 0xE0000 <= code <= 0xE007F or ch in _ZERO_WIDTH or ch in _BIDI:
            continue
        if unicodedata.category(ch) == "Cf" and ch not in "\n\t":
            continue
        out.append(ch)
    return "".join(out)


def _from_html(raw: str, hidden: list[str]) -> str:
    tree = HTMLParser(raw)
    for tag in ("script", "style", "noscript", "template", "svg", "iframe"):
        for node in tree.css(tag):
            node.decompose()
    for node in tree.css("*"):
        attrs = node.attributes
        style = html_lib.unescape(attrs.get("style") or "")
        style = re.sub(r"/\*.*?\*/", "", style, flags=re.S)
        if ("hidden" in attrs) or attrs.get("aria-hidden") == "true" or _HIDDEN_STYLE.search(style):
            txt = (node.text(separator=" ") or "").strip()
            if txt:
                hidden.append(txt[:200])
            node.decompose()
    body = tree.body or tree.root
    text = body.text(separator="\n") if body else ""
    return re.sub(r"\n\s*\n+", "\n\n", text)


def scan_posting(raw: str, is_html: bool | None = None) -> ScanResult:
    """Clean a posting (HTML or text) and report anything aimed at an AI."""
    raw = raw or ""
    flags: list[str] = []
    hidden: list[str] = []
    if is_html is None:
        is_html = bool(re.search(r"<(?:p|div|br|li|span|ul|h\d)\b", raw, re.I))
    text = _from_html(raw, hidden) if is_html else raw
    text = _strip_invisible(html_lib.unescape(text), flags)

    for excerpt in hidden:
        if _INSTRUCTION.search(excerpt):
            flags.append(f'hidden instruction removed: "{excerpt[:120]}"')
    for line in text.splitlines():
        if _INSTRUCTION.search(line):
            flags.append(f'line addressed to an AI: "{line.strip()[:160]}"')
    mixed = {w for w in re.findall(r"\w{3,}", text) if _CYRILLIC_GREEK.search(w) and _LATIN.search(w)}
    if mixed:
        flags.append("look-alike letters in: " + ", ".join(sorted(mixed)[:5]))
    text = re.sub(r"[ \t]+", " ", text).strip()
    return ScanResult(text=text[:20_000], flags=flags[:10], hidden_excerpts=hidden[:5])
