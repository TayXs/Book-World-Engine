# Book-World-Engine

Four independent projects, numbered newest first: **01** is the most recent project
you started, **04** is the first one. Each folder is self-contained, with its own
README, dependencies and tests. Run each project's commands from inside its folder.

| # | Folder | Started | What it is | Tests |
|---|---|---|---|---|
| 01 | [`01-KTA-Knowledge-to-Action/`](01-KTA-Knowledge-to-Action/) | 2026-09-29 | **Knowledge → Action**: product definition, schemas and the Mission Generation Engine specs, with a validation suite and release bundles. | `python 01-KTA-Knowledge-to-Action/tools/validate_all.py` (needs `pip install jsonschema openpyxl`) |
| 02 | [`02-Tennis-Market-Read/`](02-Tennis-Market-Read/) | 2026-09-28 | **Tennis market read**: a Claude skill that reads tennis betting markets (fair odds, probability ladder), plus the research scripts behind it. | — (research scripts need external data, see its README) |
| 03 | [`03-Watch-Worth-It/`](03-Watch-Worth-It/) | 2026-09-20 | **Watch Worth It**: Chrome extension (desktop + Android), pre-watch research for YouTube videos, no backend needed. | `cd 03-Watch-Worth-It && npm test` |
| 04 | [`04-Truthcast/`](04-Truthcast/) | 2026-09-19 | **Truthcast**: Python web app + CLI that pulls checkable claims out of YouTube videos and podcasts, researches each one against the live web, and reads back only what holds up, in plain language. Last updated 2026-11-28 (championship hardening). | `cd 04-Truthcast && pip install -e '.[dev]' && pytest` |

```
.
├── 01-KTA-Knowledge-to-Action/   start at its CLAUDE.md
├── 02-Tennis-Market-Read/
│   ├── skill/                    the skill itself (SKILL.md, scripts/, references/)
│   └── research/                 re-analysis scripts behind the skill's numbers
├── 03-Watch-Worth-It/            extension source, tests, installable zip in dist/
└── 04-Truthcast/                 Python package, web UI, tests, evals, pitch pack, Dockerfile
```
