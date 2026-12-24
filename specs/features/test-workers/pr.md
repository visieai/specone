feat(TEST-WORKERS): Test workers fit the machine

## What changed

- `SPECONE_TEST_JOBS` sets the test worker count; `--jobs` wins over it.
- A value that is not a whole number of 1 or more exits 2 with a message and runs no test.
- Outside CI the default is one worker per CPU minus the 1-minute load, and at least half the CPUs; in CI or with no load average, one per CPU.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| TEST-WORKERS-AC01 | SPECONE_TEST_JOBS sets the worker count | plugin/cli/tests/test_test_workers.py |
| TEST-WORKERS-AC02 | Bad values stop the run | plugin/cli/tests/test_test_workers.py |
| TEST-WORKERS-AC03 | The default fits the load, except in CI | plugin/cli/tests/test_test_workers.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test-spec SPEC=TEST-WORKERS` | 2 | 2026-12-23T00:52:51Z |
| green (last) | `make -C ../.. test` | 0 | 2026-12-23T18:10:36Z |

Verify: `make -C ../.. check` passed (exit 0) at 2026-12-24T00:45:07Z.

## Review

Review: 2 findings; by severity: blocker 0, major 2, minor 0, nit 0; by lens: spec-compliance 2; open 0, fixed 2, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-test-workers.md](changes/2026-12-24-test-workers.md)
