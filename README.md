# LaunchPAD

LaunchPAD finds jobs in Melbourne, applies to part-time and casual roles on the employer's own
careers site, and prepares tailored applications for IT roles that I send myself. It runs on my
Mac and is used through a website at http://localhost:3000. I built it for my own job search
while studying a Master of Cybersecurity, so it doubles as a place where I made and tested
security decisions on software that handles my credentials, my email and my personal details.
I built it with Claude Code as my coding assistant.

## What it does

| | Auto-apply | IT jobs |
|---|---|---|
| Roles | Part-time and casual work outside IT (retail, hospitality, warehouse, data annotation, design) and IT volunteer roles | IT roles: part-time, casual, full-time, graduate programs, internships |
| Daily | 30 to 50 applications, spread from 8am to 8pm | 5 to 10 prepared applications |
| Who submits | LaunchPAD, on company careers sites; Workday and PageUp forms are prefilled for me to submit | Me, after reviewing the resume and cover letter it wrote |

Around that core:

- **Finding jobs.** Job boards (LinkedIn, Seek and Indeed) are read only to find openings. Company careers
  feeds (Greenhouse, Lever, SmartRecruiters, Ashby, Workable, Workday) and any job board's
  search page, read through a browser agent, add more. Sources are edited in Settings.
- **Rules before AI.** Title, location, job type, pay ($30/hr floor outside IT), ad age, years
  of experience asked, and duplicates across boards. Most jobs stop here at no cost, and each
  keeps the reason it was left out.
- **Scoring.** Claude Haiku scores the rest against my profile, ten jobs a call, through the
  Batch API at half price for scheduled searches.
- **Getting ahead of ads.** Business news is scanned for funding, new offices and acquisitions,
  which come before hiring; graduate intakes (APS, ASD, ASIO, Big 4, banks) have a calendar with
  reminders two weeks ahead; recruitment agencies get a profile update every few weeks.
- **Outreach.** Referral posts, replies to hiring threads and cold emails. Each one is a draft
  until I approve it, and an approval can be undone for 30 seconds.
- **Inbox.** Gmail is read for interview invites, assessments, rejections and offers, which
  move applications along a pipeline board.
- **Interview practice** with feedback, built from my profile and the job ad.

## Architecture

```
dashboard/   Next.js 15 + React 19 + TanStack Query. Talks only to the local API.
launchpad/   Python 3.12, FastAPI, APScheduler, SQLAlchemy + Alembic on SQLite.
  api/        HTTP routes and the request guards
  pipeline/   search -> rules -> scoring -> where to apply
  discovery/  job sources, careers feeds, routes to an application
  runner/     daily plan, form filling (Playwright, Chrome), email applications
  coach/      resumes (Typst), letters, outreach, interview practice, dashboard numbers
  inbox/      Gmail through the Gmail API or an app password (IMAP and SMTP)
  security/   sign-in and two-factor, secrets, URL and outbound checks
```

One Chrome profile holds the job-site sign-ins, and only one task uses it at a time. AI calls
go through one client that records cost per task and stops at a monthly cap ($40 by default).

## Security decisions

The app holds an Anthropic API key, a Gmail login, signed-in browser sessions and a resume, and
it reads untrusted web pages. These are the choices I made because of that:

- **Local only, and checked.** The API answers only requests whose Host and Origin are this
  machine. Every write needs a custom `X-LaunchPAD` header, which a cross-site form cannot send.
  The dashboard checks the Host header too, which closes DNS rebinding through its proxy
  (found in a security review of this project: the proxy rewrote Host, so the API's check
  alone was not enough).
- **Optional sign-in with two-factor.** scrypt password hashing, TOTP with recovery codes,
  lockout after failed attempts, and an HttpOnly, SameSite=Strict session cookie.
- **Secrets in the macOS Keychain.** The API key and Gmail app password are written to the
  Keychain through `security`, with the value passed on stdin rather than the command line.
  The API reports whether a secret is set, not its value. Log lines are filtered for
  anything shaped like a key, and `.env` writes accept only values matching a strict pattern,
  so a pasted value cannot add lines to the file.
- **Scraped pages are data.** Text from job ads and web pages is wrapped as untrusted before it
  reaches the model, with an instruction to ignore anything in it that reads like a command.
  URLs found on pages are checked (`http`/`https` only, public addresses only) before the
  signed-in browser or the HTTP client follows them.
- **Outbound checks.** An email application is sent without asking only when the address
  belongs to the employer's domain. A post or reply is held back if it carries a phone number,
  someone else's email address or a link that isn't mine, and each forum gets at most one post
  every 21 days.
- **No CAPTCHA solving.** A human check is handed to me with a phone alert.
- **Content Security Policy** on the dashboard, and no raw HTML rendering (`dangerouslySetInnerHTML` is not used).

## Quality

- 92 Python tests (pytest), including regression tests for bugs that reached my own install.
  The fake Anthropic client in the tests accepts exactly the arguments the real SDK accepts,
  after one unsupported argument broke every AI call on a real machine while the tests passed.
- CI on every push: ruff (with the flake8-bandit security rules), pytest, pip-audit, a
  TypeScript check, the production build and npm audit.
- Security scanning on every push and weekly: CodeQL (Python, TypeScript, GitHub Actions) and
  Semgrep (registry rules plus Trail of Bits' rules), reported in the repository's Security tab.
- Third-party Claude Code skills used on this repository live in `.claude/skills/`, pinned to
  a commit, with sources and licences in `THIRD_PARTY.md`. Every file of each was checked
  for hooks, network calls, credential access and hidden instructions before it was added.

## What went wrong, and what changed

- **Job titles were matched word for word.** "picker" did not match "Pickers" and "Storeman" was
  on no list, so most jobs were left out. Matching now folds plurals and -er/-ing forms, and
  jobs that were left out get a second look whenever the rules change; 161 came back on my data.
- **A background service could not start.** macOS blocks background programs from the Desktop
  folder, so the login item failed silently. LaunchPAD now runs in the foreground from one
  double-click file.
- **The browser lock.** A sign-in window held the browser until it was closed, and closing a
  window on a Mac does not quit Chrome. Sign-ins are now detected from the site's sign-in cookie
  (names only) and the window closes itself.

## Setup

1. Install Google Chrome (and [Homebrew](https://brew.sh) if you don't have it).
2. Double-click **Start LaunchPAD.command**. The first run installs what it needs, then opens
   LaunchPAD in the browser. Keep that Terminal window open while using it; closing it stops
   everything.
3. The Set up page has five steps: Anthropic API key, resume, the usual application
   questions, Gmail (optional, with a Google app password) and a first search in test mode.

Phone alerts: install the ntfy app, subscribe to a long random topic and set
`NTFY_URL=https://ntfy.sh/<topic>` in `.env`. Gmail through Google's API instead of an app
password: create an OAuth client (Desktop app) in Google Cloud, save it as
`gmail_credentials.json` in this folder, then use Settings, Connections.

## Command line

```
launchpad start | serve | setup | doctor
launchpad search | plan | queue | apply ITEM_ID
launchpad packs [--build] | prep JOB_ID
launchpad login URL | gmail-connect | import-v1 PATH | profile build | cost
```

## Development

```
uv pip install -e ".[dev]"
ruff check launchpad tests && pytest -q
cd dashboard && npm run dev
```

Schema changes: edit `launchpad/db.py`, then
`alembic revision --autogenerate -m "what changed"`. Migrations run on start.

## Credits

Ideas and code adapted, with thanks, from MIT-licensed projects:
- [career-ops](https://github.com/career-ops-hq/career-ops) by Santiago Fernández de Valderrama:
  the Seek scanner, ATS host list, closed-posting phrases, years-of-experience reading,
  evaluation blocks, follow-up cadence and interview-prep structure.
- [ai-job-search](https://github.com/ai-job-search-dev/ai-job-search): the job-ad safety scan,
  writer and reviewer loop, echo-trap rules and Gmail status sync.
- [humanizer](https://github.com/blader/humanizer) by Siqi Chen: writing rules and the rewrite
  skill, in `launchpad/coach/humanizer/` with its MIT licence.

v1 lives on the `v1-archive` branch.
