"""Sign-in, two-factor and sessions (Settings > Security). See launchpad/security/auth.py."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from launchpad.db import get_db
from launchpad.security import auth as A

router = APIRouter(prefix="/auth")


def _token(req: Request) -> str | None:
    return req.cookies.get(A.COOKIE)


def _set_cookie(resp: Response, token: str) -> None:
    # HttpOnly: page scripts can't read it. SameSite=Strict: other sites never get it sent.
    # Not marked Secure because the site is plain http on this Mac only (the cookie never leaves it).
    resp.set_cookie(A.COOKIE, token, max_age=A.MAX_AGE, httponly=True, samesite="strict", path="/", secure=False)


def _need_session(req: Request, db: Session) -> str | None:
    token = _token(req)
    if A.enabled(db) and not A.session_valid(db, token):
        raise HTTPException(401, "Sign in first")
    return token


def _run(fn, *args):
    try:
        return fn(*args)
    except A.AuthError as e:
        raise HTTPException(e.status, str(e)) from e


def _s(body: dict, key: str, limit: int = 200) -> str:
    v = body.get(key)
    if v is not None and not isinstance(v, str):
        raise HTTPException(422, f"{key} must be text")
    return (v or "")[:limit]


@router.get("/status")
def status(req: Request, db: Session = Depends(get_db)):
    return A.status(db, _token(req))


@router.post("/login")
def login(body: dict, req: Request, resp: Response, db: Session = Depends(get_db)):
    token = _run(A.login, db, _s(body, "password"), _s(body, "code", 40), req.headers.get("user-agent", ""))
    _set_cookie(resp, token)
    return {"ok": True}


@router.post("/logout")
def logout(req: Request, resp: Response, db: Session = Depends(get_db)):
    A.end_session(db, _token(req))
    resp.delete_cookie(A.COOKIE, path="/")
    return {"ok": True}


@router.post("/password")
def set_password(body: dict, req: Request, resp: Response, db: Session = Depends(get_db)):
    """Turn sign-in on (first time), or change the password (needs the current one, and 2FA code if on)."""
    token = _need_session(req, db)
    if A.enabled(db):
        _run(A.verify_owner, db, _s(body, "current"), _s(body, "code", 40))
    _run(A.set_password, db, _s(body, "password"), token)
    if not A.session_valid(db, token):
        _set_cookie(resp, A.create_session(db, req.headers.get("user-agent", "")))
    return A.status(db, token)


@router.post("/disable")
def disable(body: dict, req: Request, resp: Response, db: Session = Depends(get_db)):
    _need_session(req, db)
    _run(A.verify_owner, db, _s(body, "password"), _s(body, "code", 40))
    A.disable(db)
    resp.delete_cookie(A.COOKIE, path="/")
    return {"ok": True}


@router.post("/2fa/start")
def totp_start(req: Request, db: Session = Depends(get_db)):
    _need_session(req, db)
    if not A.enabled(db):
        raise HTTPException(409, "Set a password first")
    return A.start_totp(db)


@router.post("/2fa/confirm")
def totp_confirm(body: dict, req: Request, db: Session = Depends(get_db)):
    token = _need_session(req, db)
    return {"recovery_codes": _run(A.confirm_totp, db, _s(body, "code", 40), token)}


@router.post("/2fa/disable")
def totp_disable(body: dict, req: Request, db: Session = Depends(get_db)):
    _need_session(req, db)
    _run(A.verify_owner, db, _s(body, "password"), _s(body, "code", 40))
    A.disable_totp(db)
    return A.status(db, _token(req))


@router.post("/recovery-codes")
def recovery(body: dict, req: Request, db: Session = Depends(get_db)):
    _need_session(req, db)
    _run(A.verify_owner, db, _s(body, "password"), _s(body, "code", 40))
    return {"recovery_codes": _run(A.regenerate_recovery, db)}


@router.get("/sessions")
def sessions(req: Request, db: Session = Depends(get_db)):
    return A.sessions_list(db, _need_session(req, db))


@router.post("/sessions/end-others")
def end_others(req: Request, db: Session = Depends(get_db)):
    A.end_all_sessions(db, keep=_need_session(req, db))
    return {"ok": True}
