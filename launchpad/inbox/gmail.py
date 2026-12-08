"""
Gmail API access (ported from v1, which worked): your own Google Cloud OAuth client,
token saved readable only by you, nothing sent without your approval.

Setup once: Google Cloud Console -> new project -> enable Gmail API -> OAuth consent
screen (External, publish to "In production" so the token doesn't expire weekly) ->
Credentials -> OAuth client ID (Desktop app) -> download as gmail_credentials.json
into the LaunchPAD folder -> `launchpad gmail-connect`.
"""
from __future__ import annotations

import base64
import html
import logging
import mimetypes
import threading
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path

from launchpad.config import get_settings
from launchpad.security.urls import one_line, valid_email

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.send",
]


def gmail_ready() -> bool:
    from launchpad.inbox import mailbox
    return get_settings().token_path.exists() or mailbox.configured()


def _api() -> bool:
    """Google API sign-in (advanced setup) if present, else the app-password setup."""
    return get_settings().token_path.exists()


def _save_token(token_json: str) -> None:
    """Write the Gmail token readable by you only, from the first byte (no window with default permissions)."""
    import os
    p = get_settings().token_path
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(token_json)
    os.chmod(p, 0o600)


def service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    tp = get_settings().token_path
    if not tp.exists():
        raise RuntimeError("Gmail not connected - run `launchpad gmail-connect` or use Settings -> Connect Gmail")
    creds = Credentials.from_authorized_user_file(str(tp), SCOPES)
    if not creds.valid:
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            _save_token(creds.to_json())
        else:
            raise RuntimeError("Gmail sign-in expired - connect Gmail again")
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def build_message(to: str, subject: str, body: str, to_name: str | None = None,
                  attachment: str | None = None, in_reply_to: str | None = None) -> dict:
    msg = compose(to, subject, body, to_name, attachment, in_reply_to)
    return {"raw": base64.urlsafe_b64encode(msg.as_bytes()).decode()}


def compose(to: str, subject: str, body: str, to_name: str | None = None,
            attachment: str | None = None, in_reply_to: str | None = None) -> EmailMessage:
    if not valid_email(to):
        raise ValueError("invalid recipient address")
    msg = EmailMessage()
    msg["To"] = formataddr((one_line(to_name, 120), one_line(to, 254))) if to_name else one_line(to, 254)
    sender = get_settings().gmail_from_address
    if sender and valid_email(sender):
        msg["From"] = sender
    msg["Subject"] = one_line(subject, 300)
    if in_reply_to:
        msg["In-Reply-To"] = one_line(in_reply_to, 300)
        msg["References"] = one_line(in_reply_to, 300)
    msg.set_content(body)
    msg.add_alternative(f"<html><body><p>{html.escape(body).replace(chr(10), '<br>')}</p></body></html>",
                        subtype="html")
    if attachment:
        p = Path(attachment)
        if p.exists() and p.is_file() and p.stat().st_size < 10_000_000:
            ctype = mimetypes.guess_type(p.name)[0] or "application/pdf"
            maintype, subtype = ctype.split("/", 1)
            msg.add_attachment(p.read_bytes(), maintype=maintype, subtype=subtype, filename=p.name)
    return msg


def send_email(to: str, subject: str, body: str, to_name: str | None = None, attachment: str | None = None) -> dict:
    if not _api():
        from launchpad.inbox import mailbox
        return mailbox.send(compose(to, subject, body, to_name, attachment))
    res = service().users().messages().send(userId="me", body=build_message(to, subject, body, to_name,
                                                                            attachment)).execute()
    return {"message_id": res.get("id", ""), "thread_id": res.get("threadId", "")}


def create_draft(to: str, subject: str, body: str, to_name: str | None = None, attachment: str | None = None) -> dict:
    if not _api():
        from launchpad.inbox import mailbox
        return mailbox.save_draft(compose(to, subject, body, to_name, attachment))
    res = service().users().drafts().create(
        userId="me", body={"message": build_message(to, subject, body, to_name, attachment)}).execute()
    return {"draft_id": res.get("id", "")}


def list_recent(query: str, max_results: int = 50) -> list[dict]:
    if not _api():
        from launchpad.inbox import mailbox
        return mailbox.list_recent(query, max_results)
    svc = service()
    ids = svc.users().messages().list(userId="me", q=query, maxResults=max_results).execute().get("messages", [])
    out = []
    for item in ids:
        m = svc.users().messages().get(userId="me", id=item["id"], format="metadata",
                                       metadataHeaders=["From", "Subject", "Date"]).execute()
        headers = {h["name"].lower(): h["value"] for h in m.get("payload", {}).get("headers", [])}
        out.append({"id": m["id"], "thread_id": m.get("threadId", ""), "from": headers.get("from", ""),
                    "subject": headers.get("subject", ""), "snippet": html.unescape(m.get("snippet", "")),
                    "internal_ms": int(m.get("internalDate", "0"))})
    return out


def thread_replies(thread_id: str) -> list[dict]:
    """Messages in a thread that someone else sent (replies to your cold email)."""
    if not _api():
        from launchpad.inbox import mailbox
        return mailbox.thread_replies(thread_id)
    svc = service()
    me = (svc.users().getProfile(userId="me").execute().get("emailAddress") or "").lower()
    t = svc.users().threads().get(userId="me", id=thread_id, format="metadata",
                                  metadataHeaders=["From", "Date"]).execute()
    out = []
    for m in t.get("messages", [])[1:]:
        headers = {h["name"].lower(): h["value"] for h in m.get("payload", {}).get("headers", [])}
        sender = headers.get("from", "")
        if me and me in sender.lower():
            continue
        out.append({"author": sender[:200], "text": html.unescape(m.get("snippet", ""))[:800],
                    "at": int(m.get("internalDate", "0")) // 1000, "url": ""})
    return out


# ── connect (OAuth, one-shot local redirect server) ─────────────────────────

_oauth_lock = threading.Lock()


def start_oauth() -> str:
    from wsgiref.simple_server import WSGIRequestHandler, make_server

    from google_auth_oauthlib.flow import InstalledAppFlow

    creds_path = get_settings().gmail_credentials_path
    if not creds_path.exists():
        raise FileNotFoundError(f"{creds_path} not found - download your OAuth client from Google Cloud Console")
    if not _oauth_lock.acquire(blocking=False):
        raise RuntimeError("A Gmail sign-in is already in progress - finish it in the open tab")
    try:
        received: dict = {}

        def app(environ, start_response):
            from wsgiref.util import request_uri
            received["uri"] = request_uri(environ)
            start_response("200 OK", [("Content-Type", "text/html; charset=utf-8")])
            return [b"<html><body style='font-family:sans-serif'>Gmail connected. You can close this tab.</body></html>"]

        class Quiet(WSGIRequestHandler):
            def log_message(self, *args):
                pass

        server = make_server("localhost", 0, app, handler_class=Quiet)
        flow = InstalledAppFlow.from_client_secrets_file(str(creds_path), SCOPES)
        flow.redirect_uri = f"http://localhost:{server.server_port}/"
        auth_url, _ = flow.authorization_url(prompt="consent", access_type="offline")
    except BaseException:
        _oauth_lock.release()
        raise

    def wait():
        try:
            server.timeout = 300
            server.handle_request()
            if "uri" in received:
                flow.fetch_token(authorization_response=received["uri"].replace("http://", "https://", 1))
                _save_token(flow.credentials.to_json())
        except Exception as e:
            logger.error(f"Gmail sign-in failed: {e}")
        finally:
            server.server_close()
            _oauth_lock.release()

    threading.Thread(target=wait, daemon=True).start()
    return auth_url
