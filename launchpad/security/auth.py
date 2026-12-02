"""
Optional sign-in for the LaunchPAD website: a password, plus two-factor codes from an
authenticator app (TOTP, RFC 6238), with one-time recovery codes.

Why it exists: the website only answers this Mac, but anything running on this Mac (another
user account, a stray script, a browser extension on another site) could otherwise use it.
Turn it on in Settings > Security.

Storage (KV "auth", in the private data folder):
  password   scrypt hash (n=2^15, r=8, p=1, random 16-byte salt); never stored or logged in clear
  totp       base32 secret; the last time-step used, so a code can't be replayed
  recovery   SHA-256 hashes of 10 one-time codes (each removed once used)
  fails      failed sign-ins; after 5 in a row sign-in is locked for 5 minutes, doubling to 1 hour
Sessions (KV "sessions"): only SHA-256 of the random 32-byte token is stored. The cookie is
HttpOnly (scripts can't read it), SameSite=Strict (never sent by other sites), path /, 7 days
at most, signed out after 12 hours idle. Changing the password or 2FA signs out everywhere else.

Locked out? `launchpad reset-login` on this Mac switches sign-in off (needs your Mac account).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from launchpad.db import kv_get, kv_set, log_event

COOKIE = "lp_session"
MAX_AGE = 7 * 24 * 3600
IDLE = 12 * 3600
MIN_PASSWORD = 10
_SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1}


class AuthError(Exception):
    def __init__(self, message: str, status: int = 401):
        super().__init__(message)
        self.status = status


# ── primitives ───────────────────────────────────────────────────────────────

def hash_password(password: str, salt: bytes | None = None, params: dict | None = None) -> dict:
    salt = salt or secrets.token_bytes(16)
    p = params or _SCRYPT
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=p["n"], r=p["r"], p=p["p"], maxmem=128 * 1024 * 1024,
                        dklen=32)
    return {"salt": salt.hex(), "hash": dk.hex(), **p}


def check_password(password: str, stored: dict) -> bool:
    if not stored or not password:
        return False
    test = hash_password(password, bytes.fromhex(stored["salt"]), {k: stored[k] for k in ("n", "r", "p")})
    return hmac.compare_digest(test["hash"], stored["hash"])


def totp_at(secret_b32: str, step: int, digits: int = 6) -> str:
    key = base64.b32decode(secret_b32.upper() + "=" * (-len(secret_b32) % 8))
    mac = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    off = mac[-1] & 0x0F
    code = (struct.unpack(">I", mac[off:off + 4])[0] & 0x7FFFFFFF) % 10 ** digits
    return str(code).zfill(digits)


def totp_verify(secret_b32: str, code: str, last_step: int = -1, now: float | None = None) -> int | None:
    """Return the matching time-step (within ±1 step of 30 s) if the code is right and not reused, else None."""
    code = "".join(ch for ch in (code or "") if ch.isdigit())
    if len(code) != 6:
        return None
    step = int((now if now is not None else time.time()) // 30)
    for s in (step, step - 1, step + 1):
        if s > last_step and hmac.compare_digest(totp_at(secret_b32, s), code):
            return s
    return None


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _norm_recovery(code: str) -> str:
    return "".join(ch for ch in (code or "").lower() if ch.isalnum())


def new_recovery_codes(n: int = 10) -> list[str]:
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    return ["-".join("".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(2)) for _ in range(n)]


# ── state ────────────────────────────────────────────────────────────────────

def state(db: Session) -> dict:
    return kv_get(db, "auth")


def _save(db: Session, st: dict) -> None:
    kv_set(db, "auth", st)
    db.commit()


def enabled(db: Session) -> bool:
    return bool(state(db).get("enabled"))


def status(db: Session, token: str | None) -> dict:
    st = state(db)
    return {"enabled": bool(st.get("enabled")), "two_factor": bool((st.get("totp") or {}).get("enabled")),
            "signed_in": bool(st.get("enabled")) and session_valid(db, token),
            "recovery_left": len(st.get("recovery") or []),
            "locked_for": max(0, int(st.get("locked_until", 0) - time.time()))}


# ── sessions ─────────────────────────────────────────────────────────────────

def create_session(db: Session, user_agent: str = "") -> str:
    token = secrets.token_urlsafe(32)
    sessions = {k: v for k, v in kv_get(db, "sessions").items() if v.get("expires", 0) > time.time()}
    sessions[_sha(token)] = {"created": time.time(), "last": time.time(), "expires": time.time() + MAX_AGE,
                             "ua": user_agent[:120]}
    kv_set(db, "sessions", sessions)
    db.commit()
    return token


def session_valid(db: Session, token: str | None) -> bool:
    if not token:
        return False
    sessions = kv_get(db, "sessions")
    s = sessions.get(_sha(token))
    now = time.time()
    if not s or s["expires"] < now or now - s["last"] > IDLE:
        return False
    if now - s["last"] > 300:                    # refresh idle timer at most every 5 minutes
        s["last"] = now
        kv_set(db, "sessions", sessions)
        db.commit()
    return True


def end_session(db: Session, token: str | None) -> None:
    sessions = kv_get(db, "sessions")
    if token and sessions.pop(_sha(token), None) is not None:
        kv_set(db, "sessions", sessions)
        db.commit()


def end_all_sessions(db: Session, keep: str | None = None) -> None:
    sessions = kv_get(db, "sessions")
    kept = {k: v for k, v in sessions.items() if keep and k == _sha(keep)}
    kv_set(db, "sessions", kept)
    db.commit()


# ── flows ────────────────────────────────────────────────────────────────────

def _check_lock(st: dict) -> None:
    left = int(st.get("locked_until", 0) - time.time())
    if left > 0:
        raise AuthError(f"Too many wrong attempts. Try again in {max(1, left // 60 + (left % 60 > 0))} min.", 429)


def _fail(db: Session, st: dict) -> None:
    st["fails"] = int(st.get("fails", 0)) + 1
    if st["fails"] % 5 == 0:
        mins = min(60, 5 * 2 ** (st["fails"] // 5 - 1))
        st["locked_until"] = time.time() + mins * 60
        log_event(db, "security", f"Sign-in locked for {mins} minutes after {st['fails']} wrong attempts")
    _save(db, st)


def _second_factor(db: Session, st: dict, code: str) -> bool:
    totp = st.get("totp") or {}
    if not totp.get("enabled"):
        return True
    step = totp_verify(totp["secret"], code, int(totp.get("last_step", -1)))
    if step is not None:
        totp["last_step"] = step
        return True
    rc = _sha(_norm_recovery(code))
    if rc in (st.get("recovery") or []):
        st["recovery"].remove(rc)
        log_event(db, "security", f"Signed in with a recovery code ({len(st['recovery'])} left)")
        return True
    return False


def login(db: Session, password: str, code: str = "", user_agent: str = "") -> str:
    st = state(db)
    if not st.get("enabled"):
        raise AuthError("Sign-in isn't switched on", 409)
    _check_lock(st)
    if not check_password(password, st.get("password")):
        _fail(db, st)
        raise AuthError("Wrong password or code")
    if (st.get("totp") or {}).get("enabled") and not code:
        raise AuthError("Enter the 6-digit code from your authenticator app", 401)
    if not _second_factor(db, st, code):
        _fail(db, st)
        raise AuthError("Wrong password or code")
    st["fails"], st["locked_until"] = 0, 0
    _save(db, st)
    log_event(db, "security", "Signed in")
    return create_session(db, user_agent)


def verify_owner(db: Session, password: str, code: str = "") -> dict:
    """Re-check the password (and 2FA code) before a sensitive change, with the same lockout."""
    st = state(db)
    _check_lock(st)
    if not check_password(password, st.get("password")) or not _second_factor(db, st, code):
        _fail(db, st)
        raise AuthError("Wrong password or code", 403)
    st["fails"] = 0
    return st


def set_password(db: Session, new: str, keep_token: str | None = None) -> None:
    if len(new or "") < MIN_PASSWORD:
        raise AuthError(f"Use at least {MIN_PASSWORD} characters", 422)
    if new.lower() in ("password123", "launchpad123", "1234567890", "qwertyuiop"):
        raise AuthError("Choose a less common password", 422)
    st = state(db)
    st["password"] = hash_password(new)
    st["enabled"] = True
    st["fails"], st["locked_until"] = 0, 0
    _save(db, st)
    end_all_sessions(db, keep=keep_token)
    log_event(db, "security", "Sign-in password set")


def disable(db: Session) -> None:
    kv_set(db, "auth", {})
    kv_set(db, "sessions", {})
    db.commit()
    log_event(db, "security", "Sign-in switched off")
    db.commit()


def start_totp(db: Session, account: str = "LaunchPAD") -> dict:
    import segno
    st = state(db)
    secret = base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")
    st["totp_pending"] = secret
    _save(db, st)
    uri = f"otpauth://totp/LaunchPAD:{account}?secret={secret}&issuer=LaunchPAD&digits=6&period=30"
    qr = segno.make(uri, error="m").svg_data_uri(scale=5, dark="#0C0B10", light="#FFFFFF")
    return {"secret": secret, "uri": uri, "qr": qr}


def confirm_totp(db: Session, code: str, keep_token: str | None = None) -> list[str]:
    st = state(db)
    secret = st.get("totp_pending")
    if not secret:
        raise AuthError("Start two-factor setup first", 409)
    step = totp_verify(secret, code)
    if step is None:
        raise AuthError("That code didn't match. Check your phone's clock and try the newest code.", 422)
    codes = new_recovery_codes()
    st["totp"] = {"enabled": True, "secret": secret, "last_step": step}
    st["recovery"] = [_sha(_norm_recovery(c)) for c in codes]
    st.pop("totp_pending", None)
    _save(db, st)
    end_all_sessions(db, keep=keep_token)
    log_event(db, "security", "Two-factor sign-in switched on")
    return codes


def disable_totp(db: Session) -> None:
    st = state(db)
    st.pop("totp", None)
    st.pop("recovery", None)
    st.pop("totp_pending", None)
    _save(db, st)
    log_event(db, "security", "Two-factor sign-in switched off")


def regenerate_recovery(db: Session) -> list[str]:
    st = state(db)
    if not (st.get("totp") or {}).get("enabled"):
        raise AuthError("Two-factor isn't on", 409)
    codes = new_recovery_codes()
    st["recovery"] = [_sha(_norm_recovery(c)) for c in codes]
    _save(db, st)
    log_event(db, "security", "New recovery codes made (the old ones stopped working)")
    return codes


def iso(ts: float) -> str:
    return (datetime(1970, 1, 1) + timedelta(seconds=ts)).isoformat()


def sessions_list(db: Session, token: str | None) -> list[dict]:
    me = _sha(token) if token else ""
    return [{"current": k == me, "created": iso(v["created"]), "last": iso(v["last"]), "device": v.get("ua", "")}
            for k, v in kv_get(db, "sessions").items() if v.get("expires", 0) > time.time()]

