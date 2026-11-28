# Repository guide

This repository holds four independent projects, one per top-level folder:

| Folder | Project | Start here |
|---|---|---|
| `truthcast/` | **Truthcast**: fact-checked digests of videos and podcasts (Python) | `truthcast/README.md` |
| `watch-worth-it/` | **Watch Worth It**: YouTube pre-watch research Chrome extension (JS) | `watch-worth-it/README.md` |
| `KTA/` | **Knowledge → Action (KTA)**: product definition and Mission Generation Engine work | `KTA/CLAUDE.md` |
| `tennis-market-read/` | **Tennis market read**: Claude skill (`skill/`) and its research scripts (`research/`) | `tennis-market-read/README.md` |

For any KTA request, including "resume KTA", "continue from project state" or "checkpoint", read `KTA/CLAUDE.md` first and follow its startup procedure. Treat `KTA/` as the project root: every path in the KTA files is relative to it.

Treat each folder as its own project root: run its install and test commands from inside it (KTA's tools are run from the repo root, as its docs say). Do not mix changes between projects in one commit.

Tests:
- Truthcast: `cd truthcast && pip install -e '.[dev]' && pytest`
- Watch Worth It: `cd watch-worth-it && npm test`
- KTA: `pip install jsonschema openpyxl && python KTA/tools/validate_all.py`
