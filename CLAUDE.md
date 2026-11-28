# Repository guide

This repository holds four independent projects, one per top-level folder, numbered newest first (01 = most recently started, 04 = first):

| Folder | Project | Start here |
|---|---|---|
| `01-KTA-Knowledge-to-Action/` | **Knowledge → Action (KTA)**: product definition and Mission Generation Engine work (formerly `KTA/`) | `01-KTA-Knowledge-to-Action/CLAUDE.md` |
| `02-Tennis-Market-Read/` | **Tennis market read**: Claude skill (`skill/`) and its research scripts (`research/`) | `02-Tennis-Market-Read/README.md` |
| `03-Watch-Worth-It/` | **Watch Worth It**: YouTube pre-watch research Chrome extension (JS) | `03-Watch-Worth-It/README.md` |
| `04-Truthcast/` | **Truthcast**: fact-checked digests of videos and podcasts (Python) | `04-Truthcast/README.md` |

For any KTA request, including "resume KTA", "continue from project state" or "checkpoint", read `01-KTA-Knowledge-to-Action/CLAUDE.md` first and follow its startup procedure. Treat that folder as the project root: every path in the KTA files is relative to it. Older KTA records (and release KTA-REL-0.1) call the folder `KTA/`.

Treat each folder as its own project root: run its install and test commands from inside it (KTA's tools are run from the repo root, as its docs say). Do not mix changes between projects in one commit.

Tests:
- KTA: `pip install jsonschema openpyxl && python 01-KTA-Knowledge-to-Action/tools/validate_all.py`
- Watch Worth It: `cd 03-Watch-Worth-It && npm test`
- Truthcast: `cd 04-Truthcast && pip install -e '.[dev]' && pytest`
