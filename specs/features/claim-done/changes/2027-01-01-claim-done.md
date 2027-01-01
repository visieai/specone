# Change note: A finished spec shows no stalled build (CLAIM-DONE)

- Type: feature
- Date: 2027-01-01
- Spec: `specs/features/claim-done/spec.md`
- Commit range: 072ebf3c9..HEAD
- Review: 2 findings; by severity: blocker 0, major 0, minor 1, nit 1; by lens: spec-compliance 2; open 0, fixed 2, waived 0.

## What changed

- CLAIM-DONE-AC01: `specone status` and `specone next` show no build and no `build_elsewhere` warning for a spec that is done or cancelled. Running its tests again, or taking it over, no longer opens its build record. Records left open by an older specone version are hidden too, also when their folder is gone.
- CLAIM-DONE-AC02: a spec that is reopened and built again shows its build again, also in a folder where it is still done. A build record whose spec state cannot be read is still shown.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| CLAIM-DONE-AC01 | new | `plugin/cli/tests/test_claims.py` |
| CLAIM-DONE-AC02 | new | `plugin/cli/tests/test_claims.py` |

## Decisions made during the work

- SPEC-CLAIM-AC01 and SPEC-CLAIM-AC04 are amended by this spec: a test run or a takeover of a finished spec records no build (owner, 2027-01-01, review finding F1).
- The folder that builds the spec decides whether it is finished. This folder decides only when that one is gone.
- Moved from the quick to the full lane: the two docs files took the change to 5 files, and the quick lane allows 3.

## Follow-ups

- None.
