# Change note: Stored waivers for audit advisories, with an expiry date (WAIVER-STORE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/waiver-store/spec.md`
- Commit range: 3eca7329..47aba24a
- Review: 3 findings; by severity: blocker 0, major 0, minor 2, nit 1; by lens: security 1, spec-compliance 2; open 0, fixed 3, waived 0.

## What changed

Advisory waivers are stored in one committed file with a reason and an expiry date (30 days). Only the owner stores one (`specone audit waive` or `/specone:waive`, by WAIVER-HUMAN); every audit output shows it, the security skill does not ask again, an expired or broken waiver never hides an advisory, and agents cannot write the file.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| WAIVER-STORE-AC01 | new | `plugin/cli/tests/test_audit.py`, `plugin/cli/tests/test_waiver_store.py` |
| WAIVER-STORE-AC02 | new | `plugin/cli/tests/test_waiver_human.py`, `plugin/cli/tests/test_waiver_store.py` |
| WAIVER-STORE-AC03 | new | `plugin/cli/tests/test_waiver_store.py` |
| WAIVER-STORE-AC04 | new | `plugin/cli/tests/test_waiver_store.py` |
| WAIVER-STORE-AC05 | new | `plugin/cli/tests/test_guard_audit.py`, `plugin/cli/tests/test_waiver_store.py` |

## Decisions made during the work

- Waivers: none.
- AC01, AC03 and AC05 amended by WAIVER-HUMAN (2026-12-23).
- Every review finding was fixed; none waived.

## Follow-ups

- None.
