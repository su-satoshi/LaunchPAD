# LaunchPAD v2

A job search that runs quietly on your Mac and shows up as a clean website at
**http://localhost:3000**. Two agents share one profile:

| | Runner | Coach |
|---|---|---|
| Roles | Part-time and casual work outside IT (retail, hospitality, warehouse, data annotation, design) and IT volunteer roles | IT roles: part-time, casual, full-time, graduate programs, internships |
| Daily | 30-50 applications, spread across the day | 5-10 review packs |
| Applies? | Yes, on company careers sites. LinkedIn, Seek, Indeed and Workday forms open prefilled for you to submit | Never. It prepares everything, you review and apply |

Nothing goes out in a burst. The Runner plans each application into a time slot
between 8am and 8pm, at most one per company a day and three a week. It puts fresh
ads first and never pads the day with weak matches.

## What's in the box

- **Search.** Seek (read directly), LinkedIn and Indeed (jobspy), company careers feeds
  (Greenhouse, Lever, SmartRecruiters, Ashby, Workable, Workday), and any job board's
  search page through the browser agent. You edit the list in Settings, Job sites.
- **Rules before AI.** Title, place, job type, pay ($30/hr floor outside IT), ad age,
  years of experience asked, duplicates across boards and company name variants. Most
  jobs stop here at no cost. Each one keeps its reason, visible under Insights.
- **AI scoring.** Haiku scores 10 jobs per call against your profile, sent once as a
  cached block, through the Batch API at half price when there's a pile.
- **Runner.**
  - Fills forms in a dedicated "LaunchPAD" Chrome profile: your real browser, no disguises.
  - Answers questions only from your profile and answer bank.
  - Pauses and pings your phone on a CAPTCHA, a sign-in wall or a question it can't
    answer. Your reply is saved, so it never asks twice.
  - Keeps a screenshot of every attempt.
  - Starts in practice mode: it fills everything and never presses Submit until you go live.
- **Coach.**
  - Fit evaluation: requirements vs your evidence, gaps, level strategy, ghost-job check.
  - Tailored resume and cover letter. A second AI reviews every line against your
    profile, and an echo-trap check flags phrases copied from the ad.
  - ATS readability check on the PDF.
  - LinkedIn referral searches (alumni, same role, recruiters) with a ready connection note.
  - A cold email, only when the ad itself publishes an address.
- **Humanizer, on by default.** Every resume line, cover letter, email, follow-up, referral
  note and forum post is checked for AI tells and rewritten to read like a person, using
  [humanizer](https://github.com/blader/humanizer). Paste a few things you've written into
  Settings, Profile, and it matches your voice. Facts, names and numbers never change.
- **Outreach.** Referral posts for Reddit, LinkedIn and Glassdoor, written to each
  subreddit's rules, and replies to hiring threads. Everything is a draft until you
  approve it; then the browser agent posts it.
- **Inbox.**
  - Reads job emails from Gmail and suggests status changes (interview, assessment,
    rejected, offer) for you to accept.
  - Interview invites create a reminder and an interview prep pack: rounds, likely
    questions, STAR stories from your profile, what to study, and a practice interview.
- **Insights.**
  - The application funnel per lane and source, and why jobs were left out.
  - Which certifications Melbourne IT ads actually ask for, and skills you're most often missing.
  - AI cost by task.
- **Cost control.** Haiku for bulk work, Sonnet for writing, Opus only to build your
  profile. A monthly spending cap (default $40) pauses AI work, with a phone alert at 80%.

## Setup (once, about 15 minutes)

1. Install Google Chrome (and [Homebrew](https://brew.sh) if you don't have it).
2. Double-click **Install LaunchPAD.command**. It installs everything, asks for your Anthropic API
   key (typed into Terminal, saved only to `.env`) and builds the website.
3. Double-click **Start LaunchPAD.command**. When it's ready, http://localhost:3000 opens in your
   browser. Keep that Terminal window open while you use it; close it to stop. Nothing runs in the
   background. In Settings > Profile, upload your resume and press **Optimise and start**.
4. Settings > Connections: connect Gmail and phone alerts, and sign in once to LinkedIn, Seek,
   Indeed, Reddit and X in the LaunchPAD Chrome window.

After an update, LaunchPAD rebuilds its website by itself on the next start.
To stop LaunchPAD, close the Terminal window that Start LaunchPAD opened.

**Gmail:** Google Cloud Console → new project → enable the Gmail API → OAuth consent
screen (External; publish it to *In production* so sign-in doesn't expire weekly) →
Credentials → OAuth client ID (Desktop app) → download it as `gmail_credentials.json`
into this folder → Settings, Connections, Connect Gmail.

**Phone alerts:** install the ntfy app, subscribe to a long random topic name, and set
`NTFY_URL=https://ntfy.sh/<that-topic>` in `.env`.

## Rules LaunchPAD follows

- Every document and answer comes only from your profile. Unknown means it asks you.
- LinkedIn, Seek, Indeed and Jora are only used to find jobs. LaunchPAD applies on the
  employer's own careers page (Greenhouse, Lever, Ashby, SmartRecruiters, Workable by itself;
  Workday, PageUp and other company forms prefilled for you to submit), or by email when the
  employer's only route is an address. Jobs with no direct route are listed, not applied to.
- No CAPTCHA solving. A human check gets handed to you with a phone alert.
- Emails, posts and replies are sent only after you approve each one, unless you switch on
  autopilot for a site or "send application emails without asking". Emails are capped
  per day, and each forum gets at most one post every 21 days.
- Your data stays on your Mac (`data/`, private to your user). The website only answers
  this computer.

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
`alembic revision --autogenerate -m "what changed"`. The app applies migrations on start.

## Credits

Ideas and code adapted, with thanks, from two MIT-licensed projects:
- [career-ops](https://github.com/career-ops-hq/career-ops) by Santiago Fernández de Valderrama:
  the Seek scanner, ATS host list, closed-posting phrases, years-of-experience reading,
  evaluation blocks, follow-up cadence and interview-prep structure.
- [ai-job-search](https://github.com/ai-job-search-dev/ai-job-search): the job-ad safety
  scan, writer and reviewer loop, echo-trap rules and Gmail status sync.
- [humanizer](https://github.com/blader/humanizer) by Siqi Chen: the writing rules and the
  rewrite skill, included in `launchpad/coach/humanizer/` with its MIT licence.

v1 lives on the `v1-archive` branch.
