feat(TRACE-TIMING): The linear-time trace test does not fail under load

## What changed

- The linear-time trace test compares a small and a 4 times larger input instead of a fixed 5-second limit, so a busy machine does not fail it.
- Too-fast runs are repeated until they are long enough to measure.
- The quadratic case counts scanned characters, and the slow-machine and cap tests use a fake clock.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| TRACE-TIMING-AC01 | The test compares two input sizes, with no fixed limit | plugin/cli/tests/test_trace.py |
| TRACE-TIMING-AC02 | Too-fast runs are made long enough to measure | plugin/cli/tests/test_trace.py |
| TRACE-TIMING-AC03 | A quadratic scan fails and a slow machine does not | plugin/cli/tests/test_trace.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `cd plugin/cli && ../../.venv/bin/python -m unittest -k TRACE_TIMING -k long_line_linear_time tests.test_trace` | 1 | 2026-12-22T16:56:44Z |
| green (last) | `make -C ../.. test` | 0 | 2026-12-23T06:50:18Z |

Verify: `make -C ../.. check` passed (exit 0).

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-trace-timing.md](changes/2026-12-24-trace-timing.md)
