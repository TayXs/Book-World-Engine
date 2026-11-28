# Tennis market read

- [`skill/`](skill/) — the `tennis-market-read` Claude skill. Start at
  [`skill/SKILL.md`](skill/SKILL.md); the fair-odds calculator is
  `skill/scripts/fair_odds.py`.
- [`research/`](research/) — the re-analysis scripts behind the skill's numbers.
  They need the external odds data described in
  [`research/README.md`](research/README.md); no data is stored in the repo.

To install the skill for Claude Code, copy or symlink `skill/` to
`~/.claude/skills/tennis-market-read/` (the skill keeps that name).
