"""
Database: one SQLite file (WAL mode) via SQLAlchemy 2. Schema changes go through
Alembic (migrations/), so upgrades never need hand-written ALTER statements.

Tables
  profile        your master profile (single row): facts every document is built from
  preferences    lanes, categories, pay rules, budgets (single row, edited in Settings)
  directories    the sites to search, each with a mode: search / auto / assisted / off
  jobs           every posting found, with filter result, score, lane and outcome
  queue_items    Runner's paced apply queue (one row per planned application)
  packs          Coach's review packs for IT roles
  outreach       cold emails, forum posts and referral messages (draft -> approved -> sent)
  inbox_items    classified Gmail messages and the status change they suggest
  reminders      follow-ups, interviews, deadlines
  preps          interview prep packs
  ai_usage       every model call with tokens and cost (drives the spending cap)
  events         activity feed
  kv             small key/value state (adaptive budgets, last sync times)
"""
from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, create_engine, event, func,
    inspect, select,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

from launchpad.config import get_settings
from launchpad.util import utcnow

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[Any]: JSON}


# ── engine ───────────────────────────────────────────────────────────────────

_engine = None
_Session: sessionmaker | None = None


def engine():
    global _engine, _Session
    if _engine is None:
        s = get_settings()
        url = s.db_url
        if url.startswith("sqlite"):
            s.data_dir.mkdir(parents=True, exist_ok=True)
            _engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})

            @event.listens_for(_engine, "connect")
            def _pragmas(conn, _rec):
                cur = conn.cursor()
                cur.execute("PRAGMA journal_mode=WAL")
                cur.execute("PRAGMA synchronous=NORMAL")
                cur.execute("PRAGMA busy_timeout=30000")
                cur.execute("PRAGMA foreign_keys=ON")
                cur.close()
        else:
            _engine = create_engine(url, pool_pre_ping=True)
        _Session = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)
    return _engine


def SessionLocal() -> Session:  # noqa: N802 - reads like a class at call sites
    engine()
    assert _Session is not None
    return _Session()


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def reset_engine() -> None:
    """Tests: drop the cached engine so a new DATABASE_URL takes effect."""
    global _engine, _Session
    if _engine is not None:
        _engine.dispose()
    _engine, _Session = None, None


# ── models ───────────────────────────────────────────────────────────────────

class Profile(Base):
    __tablename__ = "profile"
    id: Mapped[int] = mapped_column(primary_key=True)
    master: Mapped[dict[str, Any]] = mapped_column(default=dict)     # structured facts (see coach/profile.py)
    resume_text: Mapped[str] = mapped_column(Text, default="")
    resume_filename: Mapped[str] = mapped_column(String, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Preferences(Base):
    __tablename__ = "preferences"
    id: Mapped[int] = mapped_column(primary_key=True)
    data: Mapped[dict[str, Any]] = mapped_column(default=dict)       # see pipeline/prefs.py for the shape
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Directory(Base):
    __tablename__ = "directories"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)          # jobspy | ats | browser | platform
    config: Mapped[dict[str, Any]] = mapped_column(default=dict)
    mode: Mapped[str] = mapped_column(String, default="search")      # search | auto | assisted | off
    lanes: Mapped[list[Any]] = mapped_column(default=list)          # runner / coach
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_count: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String, unique=True, index=True)   # dedupe key
    source: Mapped[str] = mapped_column(String, index=True)
    directory_id: Mapped[int | None] = mapped_column(ForeignKey("directories.id", ondelete="SET NULL"))
    url: Mapped[str] = mapped_column(String)
    apply_url: Mapped[str] = mapped_column(String, default="")
    ats: Mapped[str] = mapped_column(String, default="")               # greenhouse, lever, ... or ""
    company_site: Mapped[str] = mapped_column(String, default="")      # employer's own website, when known
    # How LaunchPAD applies (job boards are only used to find jobs):
    #   ats = company careers system it can fill itself, site = company site you finish, email = by email,
    #   none = no direct route found, "" = not worked out yet
    route: Mapped[str] = mapped_column(String, default="", index=True)
    route_url: Mapped[str] = mapped_column(String, default="")
    route_email: Mapped[str] = mapped_column(String, default="")
    route_note: Mapped[str] = mapped_column(String, default="")
    title: Mapped[str] = mapped_column(String)
    company: Mapped[str] = mapped_column(String)
    company_key: Mapped[str] = mapped_column(String, index=True)
    location: Mapped[str] = mapped_column(String, default="")
    description: Mapped[str] = mapped_column(Text, default="")          # cleaned by posting_guard
    safety_flags: Mapped[list[Any]] = mapped_column(default=list)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime)
    found_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    job_type: Mapped[str] = mapped_column(String, default="")           # casual, part_time, full_time, contract, internship, graduate, volunteer
    pay_min: Mapped[float | None] = mapped_column(Float)
    pay_max: Mapped[float | None] = mapped_column(Float)
    pay_period: Mapped[str] = mapped_column(String, default="")         # hour | year | ""
    pay_hourly: Mapped[float | None] = mapped_column(Float)             # best hourly estimate
    is_it: Mapped[bool] = mapped_column(Boolean, default=False)
    is_volunteer: Mapped[bool] = mapped_column(Boolean, default=False)
    category: Mapped[str] = mapped_column(String, default="", index=True)
    lane: Mapped[str] = mapped_column(String, default="", index=True)   # runner | coach | ""

    status: Mapped[str] = mapped_column(String, default="new", index=True)
    # new -> filtered | scored -> queued/assisted (runner) or pack (coach) -> applied | skipped | expired
    filter_reason: Mapped[str] = mapped_column(String, default="")
    score: Mapped[float | None] = mapped_column(Float, index=True)
    score_detail: Mapped[dict[str, Any]] = mapped_column(default=dict)
    batch_id: Mapped[str] = mapped_column(String, default="")
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime)

    applied_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    applied_via: Mapped[str] = mapped_column(String, default="")       # runner | you
    outcome: Mapped[str] = mapped_column(String, default="")            # interview | assessment | rejected | offer | ""
    outcome_at: Mapped[datetime | None] = mapped_column(DateTime)

    pack: Mapped[Pack | None] = relationship(back_populates="job", uselist=False)


class QueueItem(Base):
    __tablename__ = "queue_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    planned_for: Mapped[datetime] = mapped_column(DateTime, index=True)   # UTC
    status: Mapped[str] = mapped_column(String, default="planned", index=True)
    # planned | running | applied | filled_dry_run | needs_you | failed | skipped | cancelled
    mode: Mapped[str] = mapped_column(String, default="auto")           # auto | assisted
    blocker: Mapped[str] = mapped_column(String, default="")            # captcha | login | question | submit | other
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str] = mapped_column(Text, default="")
    screenshot: Mapped[str] = mapped_column(String, default="")
    fields: Mapped[dict[str, Any]] = mapped_column(default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    job: Mapped[Job] = relationship()


class Pack(Base):
    __tablename__ = "packs"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), unique=True)
    status: Mapped[str] = mapped_column(String, default="drafting")    # drafting | ready | applied | dismissed | failed
    fit: Mapped[dict[str, Any]] = mapped_column(default=dict)          # summary, strengths, gaps
    resume: Mapped[dict[str, Any]] = mapped_column(default=dict)       # tailored content
    resume_pdf: Mapped[str] = mapped_column(String, default="")
    cover_letter: Mapped[str] = mapped_column(Text, default="")
    cover_pdf: Mapped[str] = mapped_column(String, default="")
    review: Mapped[dict[str, Any]] = mapped_column(default=dict)       # reviewer issues, echo flags, ATS check
    referral: Mapped[dict[str, Any]] = mapped_column(default=dict)     # search links + message
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    job: Mapped[Job] = relationship(back_populates="pack")


class Outreach(Base):
    __tablename__ = "outreach"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String)            # email | forum_post | referral_message | follow_up
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    platform: Mapped[str] = mapped_column(String, default="")   # gmail | reddit | glassdoor | linkedin
    target: Mapped[str] = mapped_column(String, default="")     # address, subreddit, or URL
    target_name: Mapped[str] = mapped_column(String, default="")
    subject: Mapped[str] = mapped_column(String, default="")
    body: Mapped[str] = mapped_column(Text, default="")
    source_note: Mapped[str] = mapped_column(String, default="")   # where the address/thread came from
    status: Mapped[str] = mapped_column(String, default="draft", index=True)
    # draft | approved | sending | sent | posted | failed | dismissed
    result: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime)
    # reply tracking: Gmail thread id or the post / comment URL
    thread_ref: Mapped[str] = mapped_column(String, default="")
    reply_count: Mapped[int] = mapped_column(Integer, default=0)
    last_reply_at: Mapped[datetime | None] = mapped_column(DateTime)
    replies: Mapped[list[Any]] = mapped_column(default=list)          # [{author, text, at, url}]
    replies_seen: Mapped[int] = mapped_column(Integer, default=0)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime)
    auto: Mapped[bool] = mapped_column(Boolean, default=False)        # posted by autopilot
    post_author: Mapped[str] = mapped_column(String, default="")      # the hiring post being answered
    post_text: Mapped[str] = mapped_column(Text, default="")
    send_after: Mapped[datetime | None] = mapped_column(DateTime)       # approved: goes out after the undo window


class InboxItem(Base):
    __tablename__ = "inbox_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    gmail_id: Mapped[str] = mapped_column(String, unique=True)
    thread_id: Mapped[str] = mapped_column(String, default="")
    sender: Mapped[str] = mapped_column(String, default="")
    subject: Mapped[str] = mapped_column(String, default="")
    snippet: Mapped[str] = mapped_column(Text, default="")
    received_at: Mapped[datetime | None] = mapped_column(DateTime)
    category: Mapped[str] = mapped_column(String, default="other")   # interview | assessment | rejection | offer | recruiter | confirmation | other
    company: Mapped[str] = mapped_column(String, default="")
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    suggestion: Mapped[str] = mapped_column(String, default="")      # outcome to set on the job
    status: Mapped[str] = mapped_column(String, default="pending")   # pending | accepted | dismissed | info


class Reminder(Base):
    __tablename__ = "reminders"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String)            # follow_up | interview | deadline | custom
    due_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    notified: Mapped[bool] = mapped_column(Boolean, default=False)


class Prep(Base):
    __tablename__ = "preps"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), unique=True)
    content: Mapped[dict[str, Any]] = mapped_column(default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AIUsage(Base):
    __tablename__ = "ai_usage"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    task: Mapped[str] = mapped_column(String)
    model: Mapped[str] = mapped_column(String)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_read: Mapped[int] = mapped_column(Integer, default=0)
    cache_write: Mapped[int] = mapped_column(Integer, default=0)
    batch: Mapped[bool] = mapped_column(Boolean, default=False)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)


class Signal(Base):
    """A hiring signal from the news (funding, new office, acquisition, expansion) before any ad appears."""
    __tablename__ = "signals"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String, unique=True)               # article link hash
    company: Mapped[str] = mapped_column(String, default="", index=True)
    kind: Mapped[str] = mapped_column(String, default="")               # funding | office | acquisition | expansion | hiring
    title: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(String, default="")
    source: Mapped[str] = mapped_column(String, default="")
    published_at: Mapped[datetime | None] = mapped_column(DateTime)
    score: Mapped[int] = mapped_column(Integer, default=0)              # 1-10: how likely they hire people like you
    why: Mapped[str] = mapped_column(Text, default="")
    domain: Mapped[str] = mapped_column(String, default="")
    email: Mapped[str] = mapped_column(String, default="")
    careers_url: Mapped[str] = mapped_column(String, default="")
    outreach_id: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String, default="new", index=True)   # new | drafted | watching | dismissed
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class GradProgram(Base):
    """A graduate / intern program with a yearly application window."""
    __tablename__ = "grad_programs"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String, unique=True)
    org: Mapped[str] = mapped_column(String, default="")
    group: Mapped[str] = mapped_column(String, default="")              # Government | Big 4 | Banks | Tech and cyber | Internships
    url: Mapped[str] = mapped_column(String, default="")
    opens: Mapped[str] = mapped_column(String, default="")              # MM-DD, typical
    closes: Mapped[str] = mapped_column(String, default="")             # MM-DD, typical
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)     # window taken from the employer's own page
    eligibility: Mapped[str] = mapped_column(String, default="")
    streams: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default="watching")     # watching | prepared | applied | hidden
    job_id: Mapped[int | None] = mapped_column(Integer)                 # the prepared application (IT jobs pack)
    page_state: Mapped[str] = mapped_column(String, default="")         # open | closed | unknown, from the page watcher
    checked_at: Mapped[datetime | None] = mapped_column(DateTime)
    reminded_for: Mapped[str] = mapped_column(String, default="")       # year already reminded
    notes: Mapped[str] = mapped_column(Text, default="")


class Agency(Base):
    """A recruitment agency: registered once, boards watched, profile kept current."""
    __tablename__ = "agencies"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String, unique=True)
    focus: Mapped[str] = mapped_column(String, default="")
    url: Mapped[str] = mapped_column(String, default="")
    search_url: Mapped[str] = mapped_column(String, default="")
    registered_at: Mapped[datetime | None] = mapped_column(DateTime)
    consultant: Mapped[str] = mapped_column(String, default="")
    consultant_email: Mapped[str] = mapped_column(String, default="")
    refresh_days: Mapped[int] = mapped_column(Integer, default=30)
    last_update_at: Mapped[datetime | None] = mapped_column(DateTime)
    directory_id: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str] = mapped_column(Text, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class InterviewSession(Base):
    __tablename__ = "interview_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    audience: Mapped[str] = mapped_column(String, default="hiring manager")
    turns: Mapped[list[Any]] = mapped_column(default=list)            # [{q, a, feedback, hint, score}]
    score: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    kind: Mapped[str] = mapped_column(String)
    message: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(default=dict)


class KV(Base):
    __tablename__ = "kv"
    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[dict[str, Any]] = mapped_column(default=dict)


# ── helpers ──────────────────────────────────────────────────────────────────

def kv_get(db: Session, key: str, default: dict | None = None) -> dict:
    row = db.get(KV, key)
    return dict(row.value) if row else dict(default or {})


def kv_set(db: Session, key: str, value: dict) -> None:
    row = db.get(KV, key)
    if row:
        row.value = value
    else:
        db.add(KV(key=key, value=value))


def log_event(db: Session, kind: str, message: str, **data: Any) -> None:
    db.add(Event(kind=kind, message=message[:2000], data=data))


def count(db: Session, stmt) -> int:
    return db.scalar(select(func.count()).select_from(stmt.subquery())) or 0


def init_db() -> None:
    """Create a fresh database, or bring an existing one up to the latest schema."""
    from alembic import command
    from alembic.config import Config
    from pathlib import Path

    eng = engine()
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    cfg.set_main_option("sqlalchemy.url", get_settings().db_url)
    cfg.attributes["connection_engine"] = eng
    if not inspect(eng).has_table("jobs"):
        Base.metadata.create_all(eng)
        command.stamp(cfg, "head")
    else:
        command.upgrade(cfg, "head")
