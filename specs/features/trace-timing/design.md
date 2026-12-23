# Design: The linear-time trace test does not fail under load (TRACE-TIMING)

## Host plan

None.

## Approach

- A new test helper module `plugin/cli/tests/timing.py` (test code, never shipped) holds `size_ratios(func, start_n, cap_n, min_small, timer)`. One attempt: with gc off (re-enabled in `finally`), time one small run of each line shape (`"A_" * n`, `"A-" * n + "x"`) from `n = 25_000`, doubling `n` (capped at 1M) until every shape's small run takes at least 50 ms; then per shape run large, small, large, small, large, so the calibration run is reused and runs alternate. Each time is at least 1 microsecond. A shape's ratio is fastest large / fastest small. If any ratio is 8 or more the attempt is repeated once. It returns the ratios of every attempt; `quadratic_shapes(attempts)` names the shapes at 8 or more in all attempts.
- `test_CLI_TRACE_AC02_long_line_linear_time` calls it with `find_ac_refs` and asserts no shape fails; its result assertions stay.
- Tests for the helper use a fake clock (the stand-in function advances it by a cost of the line length), so order, doubling, cap, reuse, retry and the time budget are checked without real timing; AC03 also runs a real quadratic and linear stand-in.
- Rejected: keeping a fixed limit with a larger bound (still measures the machine); a lock or serial marker (spec non-goal).
- Risk: load that hits only the large runs in both attempts (accepted in the spec).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/tests/timing.py (new) | ratio timing helper | TRACE-TIMING-AC01, TRACE-TIMING-AC02, TRACE-TIMING-AC03 |
| plugin/cli/tests/test_trace.py | linear-time test uses the helper; tests for the helper | TRACE-TIMING-AC01, TRACE-TIMING-AC02, TRACE-TIMING-AC03 |
| specs/features/cli-trace/spec.md | History line: test changed, AC text unchanged | TRACE-TIMING-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib `time.perf_counter`, `gc.disable`, `gc.enable`, `gc.isenabled`, `ast` | >=3.11 | stack.md; already used in plugin/cli/tests/test_test_hygiene.py |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests: the linear-time test has no fixed limit (via `absolute_limits`), the helper alternates runs, disables gc and retries once (covers: TRACE-TIMING-AC01)
- [x] 1.2 Write failing tests: start 25_000, doubling to 50 ms, cap 1M, small runs reused, zero time counts as 1 microsecond, budget under 15 s (covers: TRACE-TIMING-AC02)
- [x] 1.3 Write failing tests: quadratic stand-in fails in both attempts under 10 s; linear stand-in with a 10x slow timer and with cap equal to start passes (covers: TRACE-TIMING-AC03)
- [x] 2.1 Add plugin/cli/tests/timing.py and point the linear-time test at it (covers: TRACE-TIMING-AC01, TRACE-TIMING-AC02, TRACE-TIMING-AC03; reuse: absolute_limits (plugin/cli/tests/test_test_hygiene.py:155); new pattern: no ratio timing helper exists yet)
- [x] 2.2 CLI-TRACE History line (covers: TRACE-TIMING-AC01; reuse: History list (specs/features/cli-trace/spec.md:86))
- [x] 3.1 Amended AC03 (owner decision 2026-12-23): the quadratic case uses `RescanCounter`, a rescanning stand-in whose timer counts the characters it scanned; the 10-second wall-clock limit goes (covers: TRACE-TIMING-AC03; new pattern: RescanCounter, a stand-in that really rescans and counts its work; FakeClock only charges a made-up cost). A test-only change: no product code changes.
