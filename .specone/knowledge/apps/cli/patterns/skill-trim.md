# Patterns: SKILL-TRIM

## How we keep a route skill small without losing a rule

- Use: `plugin/skills/implement/SKILL.md` (full-lane and failure-only text sits in `full-lane.md` and `when-stuck.md` next to it; SKILL.md names the part at the step that needs it, and each rule lives in exactly one file)
- Helper: `with_parts` and `parts_text` in `plugin/cli/tests/flow_support.py` read SKILL.md plus its parts; `plugin/cli/tests/test_skill_trim.py` holds the size ceiling
- Paths: `plugin/skills/implement/full-lane.md`, `plugin/skills/implement/when-stuck.md`, `plugin/skills/verify/failures.md`, `plugin/cli/tests/test_skill_trim.py`

<!-- source: plugin/cli/tests/flow_support.py:266, updated: 2026-12-12 -->
