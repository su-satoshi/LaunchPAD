# Third-party skills in this project

These skills load automatically when Claude Code is opened in this repository. Each was copied
from its upstream repository at the commit below and checked before being added (every file read
for hooks, network calls, credential access, hidden instructions, invisible characters and
binaries, on 8 December 2026). Nothing here runs by itself: there are no hooks.

| Skill | Source | Commit | Licence |
|---|---|---|---|
| test-driven-development, verification-before-completion, systematic-debugging, requesting-code-review, receiving-code-review | [obra/superpowers](https://github.com/obra/superpowers) | 22f0b463 | MIT, Copyright (c) 2025 Jesse Vincent |
| semgrep, codeql, sarif-parsing (static-analysis plugin), differential-review, supply-chain-risk-auditor | [trailofbits/skills](https://github.com/trailofbits/skills) | 149d7b21 | CC BY-SA 4.0, Trail of Bits. These folders stay under CC BY-SA 4.0. |
| anti-ai-slop | [misbahsy/anti-ai-slop](https://github.com/misbahsy/anti-ai-slop) | 1b7d68f2 | MIT, Copyright (c) 2026 anti-ai-slop contributors |

Notes from the check:
- anti-ai-slop: `scripts/grade.py` (optional fourth gate) and `scripts/detect.py` send a draft to a
  model gateway or to Sapling's AI detector, and read an API key from a source you name. Both are
  off until you set them up. The linter and the reviewer gate run locally.
- semgrep: downloads rule packs from the Semgrep registry and the third-party rule repos it lists,
  always with `--metrics=off`.
- Superpowers' session-start hook and its `using-superpowers` skill were left out on purpose: the
  hook adds instructions to every session telling Claude it must use a skill before any reply.

MIT licence text (obra/superpowers, misbahsy/anti-ai-slop): permission is hereby granted, free of
charge, to any person obtaining a copy of this software, to deal in the software without
restriction, subject to including the copyright notice and permission notice in all copies. Full
texts: https://github.com/obra/superpowers/blob/main/LICENSE and
https://github.com/misbahsy/anti-ai-slop/blob/main/LICENSE. CC BY-SA 4.0:
https://creativecommons.org/licenses/by-sa/4.0/
