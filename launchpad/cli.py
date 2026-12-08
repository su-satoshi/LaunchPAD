"""
`launchpad` command line.

  launchpad setup                 first-time setup: data folder, database, directories, checks
  launchpad start                 API + scheduler + dashboard (http://localhost:3000)
  launchpad serve                 API + scheduler only
  launchpad import-v1 PATH        bring your profile across from v1's jobpilot.db
  launchpad profile build         turn your uploaded resume into the master profile
  launchpad search                run one search cycle now
  launchpad plan                  top up today's Runner plan and show it
  launchpad queue                 today's Runner queue
  launchpad apply ITEM_ID         apply to one queue item now (follows RUNNER_MODE)
  launchpad packs [--build]       Coach packs (build today's)
  launchpad prep JOB_ID           interview prep pack
  launchpad login URL             sign in to a site once, in the LaunchPAD Chrome profile
  launchpad gmail-connect         connect Gmail
  launchpad cost                  AI spend this month
  launchpad doctor                check everything is set up
"""
from __future__ import annotations

import asyncio
import json
import logging
import shutil
import signal
import subprocess  # noqa: S404 - starts the dashboard with a fixed command
import sys
from pathlib import Path

import typer

from launchpad.config import get_settings

app = typer.Typer(help="LaunchPAD v2 - paced job applications and an IT career coach", no_args_is_help=True)
profile_app = typer.Typer(help="Master profile")
app.add_typer(profile_app, name="profile")
ROOT = Path(__file__).resolve().parents[1]


def _db():
    from launchpad.db import SessionLocal, init_db
    get_settings().ensure_dirs()
    init_db()
    return SessionLocal()


def _log():
    fmt = "%(asctime)s %(levelname)s %(name)s: %(message)s"
    logging.basicConfig(level=logging.INFO, format=fmt)
    # Also keep a log file (data/logs/launchpad.log, 2 MB x 3), readable by you only, keys blanked out
    try:
        import os
        from logging.handlers import RotatingFileHandler
        d = get_settings().data_dir / "logs"
        d.mkdir(parents=True, exist_ok=True)
        os.chmod(d, 0o700)
        h = RotatingFileHandler(d / "launchpad.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
        h.setFormatter(logging.Formatter(fmt))
        h.setLevel(logging.INFO)
        logging.getLogger().addHandler(h)
        os.chmod(d / "launchpad.log", 0o600)
    except OSError:
        pass
    from launchpad.security.secrets import install_log_redaction
    install_log_redaction()


def _ok(flag: bool) -> str:
    return typer.style("ok", fg="green") if flag else typer.style("missing", fg="yellow")


@app.command()
def setup():
    """First-time setup."""
    from launchpad.discovery.directories import seed_directories
    db = _db()
    try:
        added = seed_directories(db)
    finally:
        db.close()
    typer.echo(f"Data folder: {get_settings().data_dir.resolve()}  |  directories added: {added}")
    doctor()


@app.command()
def doctor():
    """Check keys, browser, Gmail, alerts."""
    from launchpad.browser.agent import browser_status
    from launchpad.coach.profile import is_ready, master
    from launchpad.inbox.gmail import gmail_ready
    s = get_settings()
    db = _db()
    try:
        ready = is_ready(master(db))
    finally:
        db.close()
    b = browser_status()
    chrome = shutil.which("google-chrome") or Path("/Applications/Google Chrome.app").exists() or s.chrome_path
    rows = [("Anthropic API key", bool(s.anthropic_api_key)), ("Master profile", ready),
            ("Google Chrome", bool(chrome)), ("Stagehand installed", b["stagehand_installed"]),
            ("Gmail connected", gmail_ready()), ("Phone alerts (NTFY_URL)", bool(s.ntfy_url))]
    for name, flag in rows:
        typer.echo(f"  {name:<28} {_ok(flag)}")
    typer.echo(f"  Runner mode                  {s.runner_mode}  (dry_run fills forms but never submits)")
    typer.echo(f"  Monthly AI budget            ${s.ai_monthly_budget_usd:.2f}")


@app.command()
def serve(port: int = typer.Option(None, help="API port (default 8000)")):
    """API + scheduler."""
    import uvicorn
    _log()
    uvicorn.run("launchpad.api.app:app", host="127.0.0.1", port=port or get_settings().api_port,
                log_level="info", access_log=False)


@app.command("reset-login")
def reset_login():
    """Locked out? Switch website sign-in and two-factor off (needs your Mac account, run in this folder)."""
    from launchpad.security import auth
    db = _db()
    try:
        auth.disable(db)
    finally:
        db.close()
    typer.echo("Sign-in is off. Open LaunchPAD and set a new password in Settings > Security.")


@app.command()
def start():
    """API + scheduler + dashboard. Ctrl+C stops everything."""
    dash = ROOT / "dashboard"
    npm = shutil.which("npm")
    proc = None
    if npm and dash.exists():
        if not (dash / "node_modules").exists():
            typer.echo("Installing dashboard packages (first run only)...")
            subprocess.run([npm, "install", "--no-fund", "--no-audit"], cwd=dash, check=True)  # noqa: S603
        build_id = dash / ".next" / "BUILD_ID"
        watched = [p for root in ("src", "public") for p in (dash / root).rglob("*") if p.is_file()]
        watched += [dash / n for n in ("package.json", "tailwind.config.ts", "next.config.js", "postcss.config.mjs")
                    if (dash / n).exists()]
        stale = not build_id.exists() or any(p.stat().st_mtime > build_id.stat().st_mtime for p in watched)
        if stale:
            typer.echo("Building the website (first run, or after an update)...")
            subprocess.run([npm, "install", "--no-fund", "--no-audit"], cwd=dash, check=True)  # noqa: S603
            subprocess.run([npm, "run", "build"], cwd=dash, check=True)  # noqa: S603
        proc = subprocess.Popen([npm, "run", "start"], cwd=dash)  # noqa: S603
        typer.echo("Dashboard: http://localhost:3000")
    else:
        typer.echo("npm not found - starting the API only (install Node.js for the dashboard)")
    try:
        serve(None)
    finally:
        if proc:
            proc.send_signal(signal.SIGINT)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()


@app.command("import-v1")
def import_v1(path: Path = typer.Argument(..., help="path to v1's jobpilot.db")):
    """Import your profile and referral settings from v1."""
    from launchpad.coach.profile import import_v1 as do_import
    if not path.exists():
        raise typer.BadParameter(f"{path} not found")
    db = _db()
    try:
        typer.echo(json.dumps(do_import(db, path), indent=2))
    finally:
        db.close()


@profile_app.command("build")
def profile_build():
    """Turn your resume (uploaded or imported) into the structured master profile."""
    from launchpad.coach.profile import build_from_resume, get_profile, master
    from launchpad.util import utcnow
    db = _db()
    try:
        row = get_profile(db)
        if not row.resume_text:
            raise typer.BadParameter("no resume yet - upload it in Settings or run import-v1")
        m = build_from_resume(row.resume_text, master(db))
        m["_updated"] = utcnow().isoformat()
        row.master = m
        db.commit()
        typer.echo(f"Profile built: {len(m.get('experience', []))} roles, {len(m.get('education', []))} education. "
                   "Review it in Settings -> Profile, and fill in the Answers section.")
    finally:
        db.close()


@app.command()
def search():
    """Run one search cycle now."""
    _log()
    from launchpad.pipeline.run import run_search
    _db().close()
    typer.echo(json.dumps(asyncio.run(run_search()), indent=2, default=str))


@app.command()
def plan():
    """Top up today's Runner plan."""
    from launchpad.runner.planner import plan_today
    db = _db()
    try:
        typer.echo(json.dumps(plan_today(db), indent=2))
    finally:
        db.close()
    queue()


@app.command()
def queue():
    """Today's Runner queue."""
    from sqlalchemy import select

    from launchpad.db import QueueItem
    from launchpad.util import local_now, to_local, to_utc_naive
    db = _db()
    try:
        start_ = to_utc_naive(local_now().replace(hour=0, minute=0, second=0, microsecond=0))
        for q in db.scalars(select(QueueItem).where(QueueItem.planned_for >= start_).order_by(QueueItem.planned_for)):
            t = to_local(q.planned_for).strftime("%H:%M")
            typer.echo(f"#{q.id:<5} {t}  {q.mode:<8} {q.status:<15} {q.job.title[:45]:<45} {q.job.company[:25]}")
    finally:
        db.close()


@app.command()
def apply(item_id: int, submit: bool = typer.Option(None, help="override RUNNER_MODE for this one")):
    """Apply to one queue item now."""
    _log()
    from launchpad.runner.worker import process
    _db().close()
    typer.echo(json.dumps(asyncio.run(process(item_id, submit=submit)), indent=2))


@app.command()
def packs(build: bool = typer.Option(False, "--build", help="build today's packs now")):
    """Coach review packs."""
    from sqlalchemy import select

    from launchpad.db import Pack
    if build:
        _log()
        from launchpad.coach.packs import build_daily_packs
        _db().close()
        typer.echo(json.dumps(build_daily_packs(), indent=2))
    db = _db()
    try:
        for p in db.scalars(select(Pack).order_by(Pack.created_at.desc()).limit(20)):
            typer.echo(f"#{p.id:<4} {p.status:<9} {(p.fit or {}).get('verdict', ''):<9} {p.job.title[:45]:<45} "
                       f"{p.job.company[:25]}")
    finally:
        db.close()


@app.command()
def prep(job_id: int):
    """Build an interview prep pack."""
    from launchpad.coach.prep import build_prep
    db = _db()
    try:
        p = build_prep(db, job_id)
        typer.echo(json.dumps(p.content, indent=2, ensure_ascii=False))
    finally:
        db.close()


@app.command()
def login(url: str):
    """Open the LaunchPAD Chrome profile on URL so you can sign in once; close the window when done."""
    from launchpad.browser.agent import open_for_login
    from launchpad.security.urls import safe_http_url
    if not safe_http_url(url):
        raise typer.BadParameter("give an http(s) URL")
    typer.echo("Sign in in the Chrome window that opens, then close the window.")
    asyncio.run(open_for_login(url))
    typer.echo("Saved. LaunchPAD will reuse this sign-in.")


@app.command("gmail-connect")
def gmail_connect():
    """Connect Gmail (opens Google's sign-in in your browser)."""
    import time
    import webbrowser

    from launchpad.inbox.gmail import gmail_ready, start_oauth
    url = start_oauth()
    typer.echo(f"Opening Google sign-in...\n{url}")
    webbrowser.open(url)
    for _ in range(300):
        if gmail_ready():
            typer.echo("Gmail connected.")
            return
        time.sleep(1)
    typer.echo("Timed out - run it again.")


@app.command()
def cost():
    """AI spend this month."""
    from launchpad.coach.insights import cost as c
    db = _db()
    try:
        typer.echo(json.dumps(c(db), indent=2))
    finally:
        db.close()


def main():  # pragma: no cover
    app()


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
