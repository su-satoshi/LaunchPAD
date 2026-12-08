# Changelog

## 2.1.0 (2026-12-08)

### Added
- Set up page: API key (checked with Anthropic before saving), resume, common application
  answers, Gmail with an app password, first search.
- API key and Gmail app password stored in the macOS Keychain; log redaction for key-shaped text.
- Live search progress (phase, current source, running counts) on every page that lists jobs,
  and in the sidebar.
- "Waiting for a score" tab with on-demand scoring.
- Site sign-in detection from the site's sign-in cookie; the sign-in window closes itself.
- Hiring signals, graduate program calendar, recruitment agencies, seasonal daily targets.
- Pause all, a 30-second undo on approvals, approve-all, pipeline board, setup checklist.
- CodeQL and Semgrep in CI; regression tests.

### Fixed
- Every AI call failed with "unexpected keyword argument 'temperature'": only arguments the
  installed SDK accepts are now sent.
- Most jobs were left out as "title outside your categories": title matching now folds plurals
  and -er/-ing forms, the default titles were widened, saved job groups from v2.0 are upgraded,
  and left-out jobs are re-checked whenever the rules change.
- Browser sources reported zero jobs when page extraction failed; the failure is now shown as
  the source's error.
- The sign-in window kept the browser locked ("busy") until Chrome quit.
- The login item could not start from a folder under Desktop (macOS privacy rules); LaunchPAD
  now runs in the foreground from `Start LaunchPAD.command`.
- Volunteer Connect closed; its source is switched off on existing installs.
