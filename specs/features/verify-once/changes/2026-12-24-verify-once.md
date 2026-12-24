# Change note: One clean verify run at a commit counts for every spec with the same command (VERIFY-ONCE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/verify-once/spec.md`
- Commit range: 3eca7329..HEAD (on v032)
- Review: 7 findings; by severity: blocker 0, major 2, minor 5, nit 0; by lens: spec-compliance 7; open 0, fixed 7, waived 0.

## What changed

One clean passing verify run at a commit now counts for every spec with the byte-identical command in the same folder: other specs record a reused run marked `proven_by`. Reuse is refused when a run of that command failed for any spec at that commit, when the tree was dirty, or when a `state.json` cannot be read. The done guard accepts a `proven_by` run, and the verify skill reuses the check run. `specone context` shows a `last run:` line, and the status skill shows `proven by <ID>` from `specone status --json`.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| VERIFY-ONCE-AC01 | new | plugin/cli/tests/test_green_once.py, plugin/cli/tests/test_verify_once.py |
| VERIFY-ONCE-AC02 | new | plugin/cli/tests/test_verify_once.py |
| VERIFY-ONCE-AC03 | new | plugin/cli/tests/test_verify_once.py |
| VERIFY-ONCE-AC04 | new | plugin/cli/tests/test_skill_verify.py, plugin/cli/tests/test_verify_once.py |

## Decisions made during the work

- Owner decision 2026-12-22: `specone context` shows a `last run:` line for every spec.
- AC04 was amended twice in the final audit: the status skill reads `proven_by` from `specone status --json` (not `state list`).
- No waivers and no forced moves.

## Follow-ups

- None.
