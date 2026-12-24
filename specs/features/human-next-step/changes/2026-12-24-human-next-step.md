# Change note: A human step is shown as one copy-ready command (HUMAN-NEXT-STEP)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/human-next-step/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 4 findings; by severity: blocker 0, major 0, minor 1, nit 3; by lens: spec-compliance 4; open 0, fixed 4, waived 0.

## What changed

Amended in v0.32, with one fix. AC02 (consistency pass): help shows no next step (WAIVE-ONE-AC06). AC04 (final audit): help never runs `specone next`, so its full-path sentence names `specone` for a command shown to the user instead of the `cli_command` from `specone next`. The help skill text was fixed test-first.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| HUMAN-NEXT-STEP-AC01 | unchanged | plugin/cli/tests/test_human_next_step.py |
| HUMAN-NEXT-STEP-AC02 | changed | plugin/cli/tests/test_human_next_step.py |
| HUMAN-NEXT-STEP-AC03 | unchanged | plugin/cli/tests/test_human_next_step.py |
| HUMAN-NEXT-STEP-AC04 | changed | plugin/cli/tests/test_human_next_step.py |

## Decisions made during the work

- Owner re-approvals 2026-12-23 (v0.32 consistency pass and final audit): AC02 and AC04 amended.
- Waivers: none. Forced moves: none.

## Follow-ups

- None.
