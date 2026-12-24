feat(SLOW-TESTS): CI names the 10 slowest tests; every re-run is written down

## What changed

- `scripts/strict_tests.py` measures each test's time (AC01).
- With the `CI` environment variable set, `scripts/par_tests.py` prints the 10 slowest tests after the summary, also when the run failed; without it nothing extra is measured or printed (AC02).
- Missing timings never hide the result (AC03).
- The project testing rules say every re-run of a failed test gets a `docs/PROGRESS.md` line and a fix item (AC04).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SLOW-TESTS-AC01 | Each test's time is measured | plugin/cli/tests/test_slow_tests.py |
| SLOW-TESTS-AC02 | The run prints the 10 slowest tests | plugin/cli/tests/test_slow_tests.py |
| SLOW-TESTS-AC03 | Missing timings never hide the result | plugin/cli/tests/test_slow_tests.py |
| SLOW-TESTS-AC04 | The re-run rule is in the project rules | plugin/cli/tests/test_slow_tests.py |

## Red and green

| Phase | Command | Exit | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-22T18:09:33Z |
| green | `make -C ../.. test` | 0 | 2026-12-23T06:59:54Z |

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-slow-tests.md](changes/2026-12-24-slow-tests.md)
