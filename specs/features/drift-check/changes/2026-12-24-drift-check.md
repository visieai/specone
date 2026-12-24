# Change note: Review flags drift in other specs' ACs (DRIFT-CHECK)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/drift-check/spec.md`
- Commit range: 3eca73295cf4..HEAD (full lane)
- Review: no findings.

## What changed

`specone findings scope` lists the other specs whose files the change touches, with those files and their ACs (`other_specs`). The spec-compliance reviewer records a non-blocking `drift_ac` finding for each AC of another spec whose text no longer matches the change; the finding closes when that AC changed. The owner decides to amend that AC or revert the change.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| DRIFT-CHECK-AC01: The scope lists other specs whose files the change touches | new | plugin/cli/tests/test_drift_check.py |
| DRIFT-CHECK-AC02: The reviewer records drift as a non-blocking finding | new | plugin/cli/tests/test_drift_check.py |
| DRIFT-CHECK-AC03: The owner decides amend or revert | new | plugin/cli/tests/test_drift_check.py |

## Decisions made during the work

- Owner decision: drift is a review finding that never blocks; the owner amends or reverts.
- Final review fix: a no-newline marker line does not end the hunk (commit 0c2d0eb4).
- Amends FINDINGS-CLOSE-AC01 and CLI-FINDINGS-AC01 through History lines.
- No waivers, no forced moves, no new dependency.

## Follow-ups

- None.
