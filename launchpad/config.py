"""
All settings come from environment variables or .env (see .env.example).

Things you change day to day (lanes, pay rules, directories, budgets) live in
the database and are edited from the dashboard; this file only holds
machine-level settings and secrets.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # ── storage ──────────────────────────────────────────────────────────────
    data_dir: Path = Path("./data")
    database_url: str = ""                     # default: sqlite in data_dir

    # ── AI ───────────────────────────────────────────────────────────────────
    anthropic_api_key: str = ""
    model_fast: str = "claude-haiku-5-5"       # filter help, scoring, extraction, email sorting
    model_write: str = "claude-sonnet-5-5"     # resumes, letters, outreach, interview prep
    model_deep: str = "claude-opus-5-5"        # master profile build, weekly review
    ai_monthly_budget_usd: float = 40.0        # AI work pauses when this is reached
    ai_use_batch: bool = True                  # overnight Batch API (50% off) for scoring
    stagehand_model: str = "anthropic/claude-sonnet-5-5"

    # ── time ─────────────────────────────────────────────────────────────────
    timezone: str = "Australia/Melbourne"

    # ── Runner (applies for you) ─────────────────────────────────────────────
    runner_mode: Literal["dry_run", "live"] = "dry_run"   # dry_run fills forms but never submits
    runner_handoff_minutes: int = 10            # how long to wait for you to solve a CAPTCHA
    runner_headless: bool = False               # visible window so you can watch / step in

    # ── browser ──────────────────────────────────────────────────────────────
    chrome_path: str = ""                       # empty = auto-detect Google Chrome
    browser_profile_dir: Path | None = None     # default: data_dir/chrome-profile

    # ── Gmail ────────────────────────────────────────────────────────────────
    gmail_credentials_path: Path = Path("./gmail_credentials.json")
    gmail_token_path: Path | None = None        # default: data_dir/gmail_token.json
    gmail_from_address: str = ""
    gmail_address: str = ""                     # simple setup: your Gmail address ...
    gmail_app_password: str = ""                # ... and a Google app password (IMAP + SMTP)
    max_cold_emails_per_day: int = 10

    # ── alerts ───────────────────────────────────────────────────────────────
    ntfy_url: str = ""                          # e.g. https://ntfy.sh/your-secret-topic or self-hosted

    # ── API / dashboard ──────────────────────────────────────────────────────
    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    allowed_hosts: str = "localhost,127.0.0.1,::1"
    api_port: int = 8000

    # ── scheduler ────────────────────────────────────────────────────────────
    scheduler_enabled: bool = True
    search_every_hours: int = Field(default=4, ge=1, le=24)

    # ── derived paths ────────────────────────────────────────────────────────
    @property
    def db_url(self) -> str:
        return self.database_url or f"sqlite:///{(self.data_dir / 'launchpad.db').resolve()}"

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def profile_dir(self) -> Path:
        return (self.browser_profile_dir or self.data_dir / "chrome-profile").resolve()

    @property
    def token_path(self) -> Path:
        return (self.gmail_token_path or self.data_dir / "gmail_token.json").resolve()

    @property
    def audit_dir(self) -> Path:
        return (self.data_dir / "audit").resolve()

    @property
    def docs_dir(self) -> Path:
        return (self.data_dir / "documents").resolve()

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def hosts(self) -> set[str]:
        return {h.strip().lower() for h in self.allowed_hosts.split(",") if h.strip()}

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.audit_dir, self.docs_dir, self.profile_dir):
            d.mkdir(parents=True, exist_ok=True)
            try:
                d.chmod(0o700)          # resumes, screenshots and sign-in cookies live here
            except OSError:
                pass


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    from launchpad.security.envfile import PATTERNS
    if s.anthropic_api_key and not PATTERNS["ANTHROPIC_API_KEY"].fullmatch(s.anthropic_api_key):
        s.anthropic_api_key = ""            # the old "sk-ant-..." placeholder
    # secrets kept in the macOS Keychain take over when .env has none
    if not s.anthropic_api_key or not s.gmail_app_password:
        from launchpad.security import secrets
        s.anthropic_api_key = s.anthropic_api_key or secrets.get("ANTHROPIC_API_KEY")
        s.gmail_app_password = s.gmail_app_password or secrets.get("GMAIL_APP_PASSWORD")
    return s
