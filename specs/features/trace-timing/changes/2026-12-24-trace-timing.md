# Change note: The linear-time trace test does not fail under load (TRACE-TIMING)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/trace-timing/spec.md`
- Commit range: 3eca73295cf46909e9ec878e321dbef74493eb08..HEAD
- Review: no findings.

## What changed

- The linear-time trace test compares a small and a 4 times larger input instead of a fixed 5-second limit, so a busy machine does not fail it.
- Too-fast runs are repeated until they are long enough to measure.
- The quadratic case counts scanned characters, and the slow-machine and cap tests use a fake clock.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| TRACE-TIMING-AC01 The test compares two input sizes, with no fixed limit | new | `plugin/cli/tests/test_trace.py` |
| TRACE-TIMING-AC02 Too-fast runs are made long enough to measure | new | `plugin/cli/tests/test_trace.py` |
| TRACE-TIMING-AC03 A quadratic scan fails and a slow machine does not | new | `plugin/cli/tests/test_trace.py` |

## Decisions made during the work

- Owner decision 2026-12-23: AC03 uses a counting timer, not a wall-clock limit; owner re-approval.
- Review fixes: reuse the hygiene helper and import the timing helper directly; redundant tests trimmed.
- No waived findings and no forced moves.

## Follow-ups

- None.
