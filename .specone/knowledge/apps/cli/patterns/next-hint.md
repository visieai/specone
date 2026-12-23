## How a user skill ends its reply (closing Next rule)

- Use: `plugin/skills/spec/SKILL.md:241` (the paragraph starting "Only for a command handoff, end every reply with exactly one `Next:` line"; the same text is in the 5 user skills spec, fix, security, status and init and their `specone-*` portable copies; help writes no `Next:` line, WAIVE-ONE-AC06)
- Helper: `closing_rule` in `plugin/cli/tests/test_next_hint.py` (finds the paragraph by `RULE_START`; the test checks all 10 copies)
- Paths: `plugin/skills/spec/SKILL.md`, `plugin/cli/tests/test_next_hint.py`
<!-- source: plugin/skills/spec/SKILL.md:241, updated: 2026-12-23 -->
