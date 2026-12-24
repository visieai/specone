# Change note: CI names the 10 slowest tests; every re-run is written down (SLOW-TESTS)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/slow-tests/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

- `scripts/strict_tests.py` measures each test's time (AC01).
- With the `CI` environment variable set, `scripts/par_tests.py` prints the 10 slowest tests after the summary, also when the run failed; without it nothing extra is measured or printed (AC02).
- Missing timings never hide the result (AC03).
- The project testing rules say every re-run of a failed test gets a `docs/PROGRESS.md` line and a fix item (AC04).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SLOW-TESTS-AC01 | new | plugin/cli/tests/test_slow_tests.py |
| SLOW-TESTS-AC02 | new | plugin/cli/tests/test_slow_tests.py |
| SLOW-TESTS-AC03 | new | plugin/cli/tests/test_slow_tests.py |
| SLOW-TESTS-AC04 | new | plugin/cli/tests/test_slow_tests.py |

## Decisions made during the work

- Owner decision 2026-12-22: the slowest list only when `CI` is set.
- Review F1 was fixed.
- Waived review findings: none. Forced moves: none.

## Follow-ups

- None.
