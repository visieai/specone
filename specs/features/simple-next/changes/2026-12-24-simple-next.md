# Change note: The next step is one short command (SIMPLE-NEXT)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/simple-next/spec.md`
- Commit range: 3eca73295cf4..HEAD (full lane)
- Review: no findings.

## What changed

v0.32 amended SIMPLE-NEXT-AC02 only (SIMPLE-NEXT was done in v0.31, see `changes/2026-12-22-simple-next.md`): `/specone:help` shows no next step (WAIVE-ONE-AC06); the other skills still ask for one command per reply. The AC text matches WAIVE-ONE and today's skills.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SIMPLE-NEXT-AC01: next prints one command line | unchanged | plugin/cli/tests/test_context.py, plugin/cli/tests/test_human_next_step.py, plugin/cli/tests/test_simple_next.py |
| SIMPLE-NEXT-AC02: Skills ask for one command per reply | changed | plugin/cli/tests/test_simple_next_skills.py |

## Decisions made during the work

- v0.32 consistency pass (2026-12-23): AC02 amended to follow WAIVE-ONE; owner re-approval, then rebuilt.
- No waivers, no forced moves, no new dependency.

## Follow-ups

- None.
