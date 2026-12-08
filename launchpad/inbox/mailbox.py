"""
Gmail with an app password: IMAP to read, SMTP to send. No Google Cloud project needed.

Uses Gmail's own IMAP extensions so it behaves like the Gmail API version:
X-GM-RAW takes the same search syntax as the Gmail search box, X-GM-MSGID and X-GM-THRID
give the same message and thread ids (as hex), so stored ids work with either setup.
"""
from __future__ import annotations

import email
import email.policy
import imaplib
import re
import smtplib
import ssl
from contextlib import contextmanager
from email.utils import make_msgid, parseaddr

from launchpad.config import get_settings

IMAP_HOST, SMTP_HOST = "imap.gmail.com", "smtp.gmail.com"
TIMEOUT = 30


def configured() -> bool:
    s = get_settings()
    return bool(s.gmail_address and s.gmail_app_password)


def _ctx() -> ssl.SSLContext:
    return ssl.create_default_context()


@contextmanager
def imap(address: str | None = None, password: str | None = None):
    s = get_settings()
    m = imaplib.IMAP4_SSL(IMAP_HOST, ssl_context=_ctx(), timeout=TIMEOUT)
    try:
        m.login(address or s.gmail_address, password or s.gmail_app_password)
        yield m
    finally:
        try:
            m.logout()
        except Exception:  # noqa: S110 - closing anyway
            pass


def test_login(address: str, password: str) -> None:
    """Raises ValueError with a plain reason if Gmail refuses."""
    try:
        with imap(address, password) as m:
            m.noop()
    except imaplib.IMAP4.error as e:
        msg = str(e)
        if "Application-specific password required" in msg or "AUTHENTICATIONFAILED" in msg or "Invalid credentials" in msg:
            raise ValueError("Gmail didn't accept that address and app password. Check both and try again.") from e
        if "IMAP" in msg and "disabled" in msg.lower():
            raise ValueError("IMAP is switched off in your Gmail settings (Settings > Forwarding and POP/IMAP).") from e
        raise ValueError("Gmail refused the sign-in.") from e
    except OSError as e:
        raise ValueError("Couldn't reach Gmail. Check your internet connection.") from e


def _folder(m: imaplib.IMAP4_SSL, flag: str) -> str:
    """Find a special folder by its flag (\\All, \\Sent): its name differs by country, e.g. [Google Mail]."""
    typ, rows = m.list()
    for raw in rows or []:
        line = raw.decode(errors="replace") if isinstance(raw, bytes) else str(raw)
        if flag in line:
            name = line.rsplit(' "/" ', 1)[-1].strip()
            return name if name.startswith('"') else f'"{name}"'
    return '"[Gmail]/All Mail"' if flag == "\\All" else '"[Gmail]/Sent Mail"'


_META = re.compile(rb"X-GM-THRID (\d+) X-GM-MSGID (\d+)|X-GM-MSGID (\d+) X-GM-THRID (\d+)")


def _ids(meta: bytes) -> tuple[str, str]:
    m = _META.search(meta)
    if not m:
        return "", ""
    if m.group(1):
        thr, msg = m.group(1), m.group(2)
    else:
        msg, thr = m.group(3), m.group(4)
    return format(int(msg), "x"), format(int(thr), "x")


def _snippet(msg: email.message.EmailMessage, n: int = 800) -> str:
    part = msg.get_body(preferencelist=("plain", "html")) if hasattr(msg, "get_body") else None
    try:
        text = part.get_content() if part else ""
    except Exception:
        text = ""
    if part is not None and part.get_content_subtype() == "html":
        text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()[:n]


def _fetch(m: imaplib.IMAP4_SSL, uids: list[bytes]) -> list[dict]:
    out = []
    for uid in uids:
        typ, data = m.uid("fetch", uid, "(X-GM-MSGID X-GM-THRID INTERNALDATE BODY.PEEK[]<0.60000>)")
        if typ != "OK" or not data or not isinstance(data[0], tuple):
            continue
        meta, raw = data[0]
        msg = email.message_from_bytes(raw, policy=email.policy.default)
        mid, tid = _ids(meta)
        ts = imaplib.Internaldate2tuple(meta)
        import time
        out.append({"id": mid, "thread_id": tid, "from": str(msg.get("From", ""))[:300],
                    "subject": str(msg.get("Subject", ""))[:500], "snippet": _snippet(msg),
                    "internal_ms": int(time.mktime(ts) * 1000) if ts else 0,
                    "message_id": str(msg.get("Message-ID", ""))})
    return out


def _raw_query(q: str) -> str:
    return '"' + q.replace("\\", " ").replace('"', " ") + '"'


def list_recent(query: str, max_results: int = 50) -> list[dict]:
    with imap() as m:
        m.select(_folder(m, "\\All"), readonly=True)
        typ, data = m.uid("search", None, "X-GM-RAW", _raw_query(query))
        uids = (data[0] or b"").split()[-max_results:] if typ == "OK" else []
        return list(reversed(_fetch(m, uids)))


def thread_replies(thread_id: str) -> list[dict]:
    me = get_settings().gmail_address.lower()
    try:
        thr = int(thread_id, 16)
    except ValueError:
        return []
    with imap() as m:
        m.select(_folder(m, "\\All"), readonly=True)
        typ, data = m.uid("search", None, "X-GM-THRID", str(thr))
        uids = (data[0] or b"").split() if typ == "OK" else []
        msgs = sorted(_fetch(m, uids), key=lambda x: x["internal_ms"])
    out = []
    for x in msgs[1:]:
        if me and me in parseaddr(x["from"])[1].lower():
            continue
        out.append({"author": x["from"][:200], "text": x["snippet"], "at": x["internal_ms"] // 1000, "url": ""})
    return out


def send(msg: email.message.EmailMessage) -> dict:
    s = get_settings()
    if not msg.get("From"):
        msg["From"] = s.gmail_from_address or s.gmail_address
    if not msg.get("Message-ID"):
        msg["Message-ID"] = make_msgid(domain=s.gmail_address.split("@")[-1] or "launchpad.local")
    with smtplib.SMTP_SSL(SMTP_HOST, 465, context=_ctx(), timeout=TIMEOUT) as smtp:
        smtp.login(s.gmail_address, s.gmail_app_password)
        smtp.send_message(msg)
    # Look the message up in Sent to learn its thread, so replies can be tracked.
    thread = ""
    try:
        with imap() as m:
            m.select(_folder(m, "\\Sent"), readonly=True)
            typ, data = m.uid("search", None, "HEADER", "Message-ID", msg["Message-ID"].strip("<>"))
            uids = (data[0] or b"").split() if typ == "OK" else []
            if uids:
                found = _fetch(m, uids[-1:])
                thread = found[0]["thread_id"] if found else ""
    except Exception:  # noqa: S110 - sent fine; reply tracking just starts later
        pass
    return {"message_id": msg["Message-ID"], "thread_id": thread}


def save_draft(msg: email.message.EmailMessage) -> dict:
    import time
    s = get_settings()
    if not msg.get("From"):
        msg["From"] = s.gmail_from_address or s.gmail_address
    with imap() as m:
        typ, rows = m.list()
        drafts = next((r.decode().rsplit(' "/" ', 1)[-1] for r in rows or [] if b"\\Drafts" in r), '"[Gmail]/Drafts"')
        m.append(drafts, "\\Draft", imaplib.Time2Internaldate(time.time()), msg.as_bytes())
    return {"draft_id": ""}
