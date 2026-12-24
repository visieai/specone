# Change note: specone init adds a rule that points feature work to specone (INIT-NUDGE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/init-nudge/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 1, fixed 0, waived 0.

## What changed

AC text amended in v0.32 only; the behavior was built and proven by FINISH-TOUCHES. INIT-NUDGE-AC02: the plugin copy `plugin/templates/AGENTS.md` is removed (D0060), so the CLI copy is the one AGENTS.md template. The earlier change note `changes/2026-12-15-init-nudge.md` covers v0.25.
- 2026-12-24: amended by INIT-AGENTS-AC03: an existing `AGENTS.md` without the specone section gets it appended between comment lines (code and tests in INIT-AGENTS; this spec's tests updated).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| INIT-NUDGE-AC01 | unchanged | plugin/cli/tests/test_init.py, plugin/cli/tests/test_init_nudge.py |
| INIT-NUDGE-AC02 | changed | plugin/cli/tests/test_init_nudge.py |
| INIT-NUDGE-AC03 | unchanged | plugin/cli/tests/test_init_nudge.py |
| INIT-NUDGE-AC04 | unchanged | plugin/cli/tests/test_init_nudge.py |

## Decisions made during the work

- INIT-NUDGE-AC02 amended by FINISH-TOUCHES (2026-12-23): ACs updated to today's behavior; re-approved by akmamun 2026-12-23.
- Rebuilt with `--no-behavior-change`: spec tests green (scoped green counts, owner 2026-12-23).
- Review F1 (minor, open): the spec's `code` list named the removed template. The list now names only `plugin/cli/src/specone/templates/AGENTS.md`; the finding stays open in `review.sarif`. No waivers, no forced moves.

## Follow-ups

- Close INIT-NUDGE F1 in `review.sarif` (the `code` list no longer names `plugin/templates/AGENTS.md`).
