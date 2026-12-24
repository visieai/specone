---
id: TEST-WORKERS
title: Test workers fit the machine
status: active
owner: akmamun
app: cli
code: [scripts/par_tests.py, scripts/test_spec.py, CONTRIBUTING.md]
tests: [plugin/cli/tests/test_test_workers.py]
test: make -C ../.. test
depends_on: [TEST-FAST, CI-FAST, CI-WINDOWS-FAST, SLOW-TESTS]
last_reviewed: 2026-12-24
---

# Test workers fit the machine

## Purpose

`make test`, `make check` and `make test-spec` run test files through `scripts/par_tests.py`. It starts one worker per CPU (`os.cpu_count()`). Only a hand-typed `--jobs N` on the script itself can change that; the make targets cannot. When 4 builds ran at once on a 10-core machine, the load reached about 290 and timing tests failed. This spec adds the usual ways to fit the run to the machine. An environment variable, `SPECONE_TEST_JOBS`, sets the worker count, as `make -j` and pytest-xdist's `-n` do. When it is not set, a local run starts fewer workers while the machine is already busy, as `make -l` and `ninja -l` do. CI keeps one worker per CPU.

## Users and scenarios

- A contributor runs 4 builds in parallel worktrees. A `make check` that starts while the others already run sees the high load and starts fewer workers, so the timing tests pass.
- A contributor on a shared machine runs `SPECONE_TEST_JOBS=2 make check`; every suite runs with 2 workers.
- A typo such as `SPECONE_TEST_JOBS=two` stops the run at once with a clear message, instead of running with a guess.
- CI on GitHub runners keeps one worker per CPU; the Windows job keeps `--jobs 8`.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| Ways to set the worker count through `make test`, `make check`, `make test-spec` | 0 | 1 (`SPECONE_TEST_JOBS`) |
| Workers a local run starts on 10 CPUs at 1-minute load 0 | 10 | 10 |
| Workers on 10 CPUs at load 8.4 | 10 | 5 |
| Workers on 10 CPUs at load 290 | 10 | 5 |
| Workers in CI (`CI` set), any load | one per CPU | one per CPU |
| Full `make check` while 3 other builds run on one machine (recorded in the change note) | timing tests failed | passes |

## Requirements

- When `SPECONE_TEST_JOBS` holds a whole number of 1 or more and no `--jobs` is given, the system shall start that many workers.
- When `--jobs` is given, the system shall use it and ignore `SPECONE_TEST_JOBS`.
- If the setting in use (`--jobs`, else `SPECONE_TEST_JOBS`) is not a whole number of 1 or more, then the system shall exit 2 with a message and run no test.
- While `CI` is not set and the load average can be read, the system shall start one worker per CPU minus the whole part of the 1-minute load, and at least half the CPUs (and at least 1).
- When `CI` is set or the load average cannot be read, the system shall start one worker per CPU.

## Acceptance criteria

### TEST-WORKERS-AC01: SPECONE_TEST_JOBS sets the worker count

- **Given** `SPECONE_TEST_JOBS=3` in the environment and a project with test files
- **When** `par_tests.py` runs with no `--jobs`, and when `scripts/test_spec.py` runs a spec's modules
- **Then** both run with 3 workers, and the summary line says `3 workers`
- **And** with `SPECONE_TEST_JOBS=3` and `--jobs 5`, the run uses 5 workers (the flag wins); with `--jobs 5` the variable is not read, so even `SPECONE_TEST_JOBS=two` runs 5 workers
- **And** an empty or all-space value counts as not set

### TEST-WORKERS-AC02: Bad values stop the run

- **Given** `SPECONE_TEST_JOBS` set to `0`, `2.5`, `two` or `٣` (a non-ASCII digit), or `--jobs 0`
- **When** `par_tests.py` or `scripts/test_spec.py` starts
- **Then** it exits 2 before any test runs, and its stderr names the setting and the value, for example `par_tests: SPECONE_TEST_JOBS must be a whole number of 1 or more, got '0'`; a bad `--jobs` gives the usual argparse usage line and an error naming `--jobs` and the value

### TEST-WORKERS-AC03: The default fits the load, except in CI

- **Given** no `SPECONE_TEST_JOBS` and no `--jobs`, on a machine with 10 CPUs
- **When** `par_tests.py` or `scripts/test_spec.py` picks the worker count
- **Then** with `CI` unset and a 1-minute load of 0.0, 3.2, 8.4 and 290.0, it starts 10, 7, 5 and 5 workers (CPUs minus the whole part of the load, at least half the CPUs and at least 1)
- **And** when the load lowered the count below the CPU count, the summary line adds the reason, for example `5 workers (load 8.4 on 10 CPUs)`; a count from `--jobs`, from `SPECONE_TEST_JOBS` or not lowered keeps today's summary
- **And** with `CI` set and non-empty (as SLOW-TESTS-AC02 tests it), it starts 10 workers at any load and reads no load
- **And** where `os.getloadavg` does not exist (Windows) or raises `OSError`, it starts 10 workers with no error

## Constraints and non-goals

- Standard: the variable follows `make -j N` and pytest-xdist's `-n N` (a fixed count). pytest-xdist also reads `PYTEST_XDIST_AUTO_NUM_WORKERS`, and CTest reads `CTEST_PARALLEL_LEVEL`. The load rule follows `make -l` and `ninja -l`, which start fewer jobs while the load average is high.
- The load is read once, when the run starts. The 1-minute load lags, so builds that start at the same moment may still all start many workers. That is accepted; `SPECONE_TEST_JOBS` is the fix for it.
- The load is the 1-minute value from `os.getloadavg()`. The CPU count stays `os.cpu_count()`, as today. No CPU-affinity or container quota check.
- CI keeps one worker per CPU: GitHub runners run one job each, and a load from tool setup would only slow the job. CI-FAST and CI-WINDOWS-FAST stay as they are; the Windows job keeps `--jobs 8`.
- No upper limit: a larger number than the module count only leaves threads idle.
- `--jobs 0` ran 1 worker before and now exits 2. Only CI passes `--jobs` (with 8), so nothing else changes.
- The variable is read by `par_tests.py` and `scripts/test_spec.py`; the make targets pass it on through the environment. No new make variable.
- No new dependency; standard library only.
- `CONTRIBUTING.md`'s `make test` row names `SPECONE_TEST_JOBS` and the load rule; a doc line, with no test of its own.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.
- Not in scope: making single timing tests less sensitive to load, a `--load` flag, an `auto` value, and the eval and mass runners.
- Amends: the CI-WINDOWS-FAST Constraint "`make test` keeps one worker per CPU" (now one per CPU minus the load, or `SPECONE_TEST_JOBS`), through `specone amend` and the owner's approval once this spec is approved. It has a History line now.

## Glossary

- **Worker**: one test file run as its own process; `par_tests.py` runs several at a time.
- **Load average**: the average number of processes running or waiting for a CPU over the last minute, as `os.getloadavg()` reports it on macOS and Linux.
- **par_tests**: `scripts/par_tests.py`, which runs each test file in its own process, in parallel (TEST-FAST).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-23: Created (owner put it into v0.32 on 2026-12-23: test workers fit the machine).
- 2026-12-23: Spec review applied: the flag skips the variable, `--jobs` errors use argparse, the load reason shows only for the default, scenarios match the load lag.
- 2026-12-23: Redundancy pass: AC04 (CONTRIBUTING row test) cut to a Constraint; And-lines on spaces, above-CPU counts, digit-only and `cpu_count() is None` (today's behaviour) cut; bad-value list shortened.
- 2026-12-23: TEST-WORKERS-AC03 amended: v0.32 speed audit: owner decision 2026-12-23 ("Floor at half the CPUs"): a busy machine still starts at least half the CPUs as workers, so a full test run fits the 900 s limit.
- 2026-12-23: TEST-WORKERS-AC03 amended: v0.32 final audit (2026-12-23): AC text follows the audit fixes and owner decisions; owner re-approval
- 2026-12-24: Done (full lane); change note changes/2026-12-24-test-workers.md.
