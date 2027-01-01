feat(TIMEOUT-SWEEP): the Linux timeout finds marked processes without ps

## What changed

- TIMEOUT-SWEEP-AC01: on Linux, when a test run times out and `ps` is missing, fails or hangs, specone still finds and stops every process that carries the run's mark. A hanging `ps` no longer uses up the time for the search and the kill. Processes outside the run are not touched.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| TIMEOUT-SWEEP-AC01 | Linux cleans up without ps | `plugin/cli/tests/test_timeout_sweep.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=TIMEOUT-SWEEP` | 2 | 2027-01-01T12:58:50Z (0.7 s) |
| green | `make -C ../.. test-spec SPEC=TIMEOUT-SWEEP` | 0 | 2027-01-01T13:08:27Z (0.7 s) |

The verify run is in `state.json`. The Linux end-to-end test was skipped on macOS; CI runs it.

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2027-01-01-timeout-sweep.md](changes/2027-01-01-timeout-sweep.md)
