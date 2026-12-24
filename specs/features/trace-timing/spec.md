---
id: TRACE-TIMING
title: The linear-time trace test does not fail under load
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [CLI-TRACE, TEST-HYGIENE]
last_reviewed: 2026-12-24
---

# The linear-time trace test does not fail under load

## Purpose

`test_CLI_TRACE_AC02_long_line_linear_time` in `plugin/cli/tests/test_trace.py` checks that `find_ac_refs` (`plugin/cli/src/specone/trace.py`) reads a 1M-character line in linear time. It does this with a fixed limit: the two scans must finish in under 5 seconds. On a busy machine (two test runs in parallel) it took 7.2 s and failed, although the code was still linear. A fixed limit measures the machine, not the code. This spec makes the test compare the time of two input sizes instead, as TEST-HYGIENE-AC02 already does for the guard's speed tests, so it passes on any machine speed and still fails for quadratic code.

## Users and scenarios

- A maintainer runs `make test` while another suite runs: the test passes when the code is linear.
- A change makes `find_ac_refs` quadratic: the test fails on any machine.

## Requirements

- When the linear-time test runs, the system shall compare the time of a small and a large input instead of a fixed time limit.
- When `find_ac_refs` is quadratic, the system shall fail the test.
- When the machine is slow or busy, the system shall not fail the test for linear code.

## Acceptance criteria

### TRACE-TIMING-AC01: The test compares two input sizes, with no fixed limit

- **Given** `test_CLI_TRACE_AC02_long_line_linear_time`
- **When** it runs
- **Then** it times `find_ac_refs` on the same two line shapes as today: `"A_" * n` and `"A-" * n + "x"`
- **And** each shape is timed at a small size `n` and at `4 * n`, and the fastest of 3 runs of each size counts
- **And** small and large runs alternate (small, large, small, large, small, large)
- **And** garbage collection is off while timing (`gc.disable`, re-enabled in a `finally` block)
- **And** for each shape separately, it checks that the large time is below 8 times the small time (linear gives about 4, quadratic about 16)
- **And** if a shape's ratio is 8 or more, the whole measurement is repeated once; the test fails only when a shape is 8 or more in both attempts
- **And** `absolute_limits` of `plugin/cli/tests/test_test_hygiene.py` finds no fixed limit in the test function or in the timing helper it calls
- **And** its result assertions stay: both long lines give `[]`, and `"A_" * 1000` followed by `LOGIN_AC03` still gives the one hyphen-form ID

### TRACE-TIMING-AC02: Too-fast runs are made long enough to measure

- **Given** a fast machine where the small input takes only a few milliseconds
- **When** the test picks its sizes
- **Then** it starts at `n = 25_000` and doubles `n` until the fastest small run of each shape takes at least 50 ms
- **And** it stops doubling at `n = 1_000_000` and then compares the sizes it has, so it never loops without end
- **And** the large size `4 * n` is then timed; the small runs already measured are reused, not measured again
- **And** a time of 0 counts as 1 microsecond, so it never divides by zero
- **And** the whole test, retry included, takes under 15 s on the CI runner under coverage

### TRACE-TIMING-AC03: A quadratic scan fails and a slow machine does not

- **Given** the timing helper the test uses, which takes the function, the start `n`, the cap `n`, the minimum small time and a timer (default `time.perf_counter`) as parameters
- **When** it is called with a deliberately quadratic stand-in for `find_ac_refs` (one that rescans `line[:i]` at each character `i`), start `n = 500`, cap `n = 4_000` and a minimum small time of 5 ms
- **Then** it reports a ratio of at least 8 in both attempts (the check fails); the quadratic case uses a timer that counts the characters scanned, so it needs no wall-clock limit
- **And** called with a linear stand-in and a timer that reports every duration 10 times longer (a slow machine), it reports a ratio below 8 (the check passes)
- **And** called with a linear stand-in and a cap equal to the start `n`, it stops at the cap and reports a ratio below 8 (the cap branch)
- **And** these tests run in `make test` and name CLI-TRACE-AC02 and TRACE-TIMING-AC03

## Constraints and non-goals

- No AC text changes: CLI-TRACE-AC02 names no time limit (its linear-time promise is in the `find_ac_refs` docstring and the test), so nothing is amended; CLI-TRACE gets a History line "test changed, AC text unchanged".
- The timing helper lives in the test file (or `plugin/cli/tests/`), never in the shipped CLI.
- Out of scope, kept as they are: the other fixed-limit timing tests (`test_guard.py`, `test_hardening.py`, `test_approve_pr.py`) and FIX-BATCH-THREE-AC07, whose AC text names "under 1 second" (changing that needs its own proposal). None of them has failed under load so far.
- Load that starts or stops between runs is reduced by alternating runs, the fastest of 3 and one retry. Remaining risk, accepted: load that hits only the large runs in both attempts. A real quadratic change fails by a wide margin (about 16 against 8).
- Retry once, not more (owner decision): a second attempt removes most load skew at little cost; more retries would hide a real slowdown and add time.
- Time budget under 15 s (owner decision): the start `n = 25_000` keeps the slow-machine case short. Under coverage on CI, 1M characters take about 0.55 s, so starting at today's 1M-character size would exceed 15 s with 3 runs, 2 shapes and a retry.
- Timer resolution: `time.perf_counter` has sub-microsecond resolution on Linux, macOS and Windows. The 50 ms minimum small time keeps resolution error far below 1%. `time.time` and `time.monotonic` are not used, because on Windows they can tick at about 15.6 ms.
- The test must also pass when other tests run at the same time: `make test` runs test modules in parallel, and two `make test` runs can overlap. The ratio check, alternating runs and the retry are the protection; no lock or serial marker is added.
- Linear code can show a ratio above 4 from memory and cache effects on large strings. The 8x bound leaves room for this. Measured on the build machine (macOS, Python 3.15, heavy parallel load, load average 20 to 70): linear ratios 3.9 to 7.4 for `find_ac_refs`; the rescanning stand-in of AC03 gave 8.4 to 41.
- Same behavior on Linux, macOS and Windows; only the standard library (`time`, `gc`) is used. No new dependency.

## Glossary

- **Ratio check**: comparing the time for a 4 times larger input with the time for the small one; the machine's speed cancels out.
- **Linear time**: the work grows in step with the input, so 4 times the input takes about 4 times as long.
- **Quadratic**: the work grows with the square of the input, so 4 times the input takes about 16 times as long.
- **Fastest of 3 runs**: each size is timed 3 times and the shortest time counts, because outside pauses only make a run slower.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-22: Created (v0.32 plan item C1).
- 2026-12-22: Revised after spec review: per-shape ratio, alternating runs, gc off, one retry, 15 s budget, helper parameters and slow-timer and cap checks in AC03.
- 2026-12-23: Amended (owner decision 2026-12-23): AC03's quadratic case uses a counting timer, not a 10-second wall-clock limit, so a busy machine cannot fail it.
- 2026-12-23: TRACE-TIMING-AC03 amended: owner decision 2026-12-23: timing and upgrade checks must not fail on a busy machine or on the new .specone/.gitignore line
- 2026-12-24: Done (full lane); change note changes/2026-12-24-trace-timing.md.
