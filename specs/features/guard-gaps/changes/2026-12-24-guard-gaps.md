# Change note: Close the --force and human-only guard gaps from the FIX-BATCH-FOUR review (GUARD-GAPS)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/guard-gaps/spec.md`
- Commit range: 3eca7329..HEAD (on v032)
- Review: 4 findings; by severity: blocker 0, major 1, minor 1, nit 2; by lens: security 2, spec-compliance 2; open 1, fixed 3, waived 0.

## What changed

v0.32 changed only GUARD-GAPS-AC03's text, amended by WAIVE-ONE (which built and proved it): `accept` is removed, `waive` takes `--type` and several findings, and the help description lists commands only. GUARD-GAPS-TWO-AC01 lifted the Constraint that `python3 -m specone.__main__` and other submodule forms are not caught. No code changed for this spec.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| GUARD-GAPS-AC01 | unchanged | plugin/cli/tests/test_guard_gaps.py |
| GUARD-GAPS-AC02 | unchanged | plugin/cli/tests/test_guard_gaps.py |
| GUARD-GAPS-AC03 | changed | plugin/cli/tests/test_guard_gaps.py |

## Decisions made during the work

- Amended through `specone amend` after the owner approved WAIVE-ONE and GUARD-GAPS-TWO (D0034).
- No waivers and no forced moves.

## Follow-ups

- F4 (nit, open): `stale-submodule-non-goal`.
