# Book-World-Engine

This repository holds four independent projects. Each folder is self-contained, with
its own README, dependencies and tests. Run each project's commands from inside its
folder.

| Folder | Project | What it is | Tests |
|---|---|---|---|
| [`truthcast/`](truthcast/) | **Truthcast** | Python web app + CLI: pulls checkable claims out of YouTube videos and podcasts, researches each against the live web, and reads back only what holds up, in plain language. | `cd truthcast && pip install -e '.[dev]' && pytest` |
| [`watch-worth-it/`](watch-worth-it/) | **Watch Worth It** | Chrome extension (desktop + Android): pre-watch research for YouTube videos, no backend needed. | `cd watch-worth-it && npm test` |
| [`KTA/`](KTA/) | **Knowledge → Action** | Product definition, schemas and the Mission Generation Engine specs, with a validation suite and release bundles. | `pip install jsonschema openpyxl && python KTA/tools/validate_all.py` |
| [`tennis-market-read/`](tennis-market-read/) | **Tennis market read** | A Claude skill that reads tennis betting markets (fair odds, probability ladder), plus the research scripts behind it. | — (research scripts need external data, see its README) |

```
.
├── truthcast/            Python package, web UI, tests, evals, pitch pack, Dockerfile
├── watch-worth-it/       browser extension source, tests, installable zip in dist/
├── KTA/                  Knowledge → Action project (start at KTA/CLAUDE.md)
└── tennis-market-read/
    ├── skill/            the skill itself (SKILL.md, scripts/, references/)
    └── research/         re-analysis scripts behind the skill's numbers
```
