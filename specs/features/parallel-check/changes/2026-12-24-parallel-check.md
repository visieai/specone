# Change note: Two make check runs in one folder both pass (PARALLEL-CHECK)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/parallel-check/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 2 findings; by severity: blocker 0, major 0, minor 2, nit 0; by lens: spec-compliance 2; open 0, fixed 2, waived 0.

## What changed

Two `make check` runs in one folder both pass. `make coverage` makes its own temporary folder with `mktemp -d`, keeps the CLI and review coverage data there (`COVERAGE_FILE`), and a shell `trap` removes the folder on every exit, including INT and TERM. A failed delete is reported.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| PARALLEL-CHECK-AC01 | new | plugin/cli/tests/test_parallel_check.py |
| PARALLEL-CHECK-AC02 | new | plugin/cli/tests/test_parallel_check.py |
| PARALLEL-CHECK-AC03 | new | plugin/cli/tests/test_parallel_check.py |

## Decisions made during the work

- Built as v0.32 plan item B4.
- Owner decision 2026-12-22: the recipe stays in the Makefile with `mktemp -d` and a shell `trap`; no Python script. ACs amended and re-approved.
- Review fixes F1, F2: INT/TERM held while the folder is made and deleted; a failed delete is reported.
- Waivers: none. Forced moves: none.

## Follow-ups

- None.
