---
id: SLOW-TESTS
title: CI names the 10 slowest tests; every re-run is written down
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [TEST-FAST, TEST-HYGIENE]
last_reviewed: 2026-12-24
---

# CI names the 10 slowest tests; every re-run is written down

## Purpose

In v0.31.0 a timing-sensitive test failed under parallel load; it was found by chance and re-run without a note. `scripts/par_tests.py` prints only a pass or fail summary, so nobody sees which tests are slow. Now every CI run prints its 10 slowest tests; a local run prints them when `CI` is set, as pytest prints durations only on request. The project rules say that every re-run of a failed test gets a `docs/PROGRESS.md` line and a fix item.

## Users and scenarios

- A developer opens a CI log, or runs `CI=1 make test` locally, and sees, after the summary, the 10 slowest tests with their times.
- A test fails, passes on a re-run: the developer writes the re-run in `docs/PROGRESS.md` and adds a fix item, instead of moving on.

## Requirements

- When `scripts/par_tests.py` finishes with the `CI` environment variable set, the system shall print the 10 slowest tests across all test files of that run, also when the run failed.
- When `CI` is not set, the system shall measure and print nothing extra.
- When a developer reads the project testing rules, the system shall state that every re-run of a failed test gets a `docs/PROGRESS.md` line and a fix item.

## Acceptance criteria

### SLOW-TESTS-AC01: Each test's time is measured

- **Given** `scripts/strict_tests.py` running one test module
- **When** each test ends (pass, fail, error or skip)
- **Then** its wall time, from startTest to the end of stopTest (so setUp, tearDown and the leak check are included), is written as one line `<test id> <seconds>`
- **And** the line goes to the per-worker timing file that `par_tests.py` names with a `strict_tests.py` command-line option, never an environment variable, and not to the test's own output
- **And** so a test that starts its own `strict_tests.py` or `par_tests.py` run never writes into the outer run's file
- **And** each line is appended and flushed in UTF-8 as soon as its test ends
- **And** with no timing file named (strict_tests.py run directly, or `par_tests.py` run without `CI`), nothing is written
- **And** a timing file that cannot be opened or written never changes any test's result or the worker's exit code
- **And** the strict leak checks (TEST-HYGIENE-AC04) are unchanged

### SLOW-TESTS-AC02: The run prints the 10 slowest tests

- **Given** a `scripts/par_tests.py` run (with or without `--coverage`, as in `make test` and `make check`) with the `CI` environment variable set to a non-empty value, as GitHub Actions sets it
- **When** it ends
- **Then** after any failed-module output and the `OK:` or `FAILED:` summary, it prints on stdout `10 slowest tests:` and up to 10 lines `<seconds>s <project>: <test id>`, as the last output
- **And** the lines are slowest first, ties ordered by test ID, times with two decimals; with fewer than 10 tests it prints them all
- **And** failed and skipped tests are listed too
- **And** when no timing was read, it prints `10 slowest tests: none recorded`
- **And** the exit code is the same as without the list
- **And** with `CI` unset or empty, no timing file is named and the output is exactly as before this spec

### SLOW-TESTS-AC03: Missing timings never hide the result

- **Given** a worker that crashed or was killed before writing its timing file, or a timing file with a broken line
- **When** `par_tests.py` builds the list
- **Then** it lists the timings it could read, and prints one line naming each module whose timing file is missing; an existing empty file means the module ran no test and is not named
- **And** lines are read in UTF-8 with any line ending, and a broken line, a partial last line included, is skipped
- **And** the run's exit code is unchanged
- **And** timing files live in one `tempfile.mkdtemp` folder per run, removed in a `finally` block, so a failure or Ctrl-C also removes it and a re-run never reads old timings
- **And** a file that cannot be deleted is skipped silently and never changes the exit code
- **And** two runs at the same time each use their own temp folder

### SLOW-TESTS-AC04: The re-run rule is in the project rules

- **Given** `CONTRIBUTING.md` ("How changes are made")
- **When** a developer reads item 2 (Tests first)
- **Then** it says a failed test is never re-run silently
- **And** each re-run adds a `docs/PROGRESS.md` line with the test ID, the failure and the date
- **And** each re-run gets a fix item: a draft spec, a fix commit or a `docs/proposals/` file
- **And** it points to the `10 slowest tests:` list in the CI log (or `CI=1 make test` locally) to find slow tests

## Constraints and non-goals

- Whether a developer actually writes the PROGRESS.md line is a process rule and is not tested; only the rule text (AC04) is.
- No time limit and no warning: the list only reports times, and nothing fails or warns because of them. Times are wall-clock times on the machine that ran them. The list is not saved between runs.
- The list is printed only with `CI` set (owner decision 2026-12-22), as pytest prints durations only with `--durations`: local output stays short.
- One list per suite (owner decision 2026-12-22): `make check` and `make coverage` run `par_tests.py` once per suite under coverage, so they print one list each, and the times include coverage overhead. `make test` and CI `os-tests` pass both suites to one run and print one list.
- No per-worker timeout (owner decision 2026-12-22): `par_tests.py` has none today, so "timed out" is not a case here. A run killed from outside (CI job timeout, SIGKILL) prints no list.
- Class and module setup and teardown time is not listed: unittest gives no test to attribute it to. A slow fixture shows as a slow module run time, not in the list.
- CI prints the list in every job that runs `par_tests.py` (`check`, `os-tests` on macOS and Windows); test IDs use the dotted module name, so Windows and POSIX print the same IDs.
- `make test-spec` (TEST-FAST-AC01) also prints the list when `CI` is set, since it uses the same runner.
- No git state is read or written, so a dirty tree does not matter. Timing files go only to the system temp folder, never into the repository, so a run leaves the tree unchanged.
- Existing TEST-FAST tests on `par_tests.py` output keep passing; only the list is added after the summary. Tests that start `par_tests.py` set or clear `CI` themselves, so they give the same result locally and in CI.
- No new dependency; standard library only (Python 3.11 has no `unittest --durations`).

## Glossary

- **Re-run**: running a test, a test file or a whole check again after it failed, without changing code.
- **Worker**: one `strict_tests.py` process that runs one test file.
- **Timing file**: the temp file where a worker writes one `<test id> <seconds>` line per test.
- **Wall time**: elapsed clock time, not CPU time.
- **Test ID**: unittest's dotted ID, such as `tests.test_x.Class.test_y`.
- **Fix item**: a draft spec, fix commit or proposal that removes the cause of a re-run.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

- [x] Should `make check` print one combined list for both suites?: no, one list per suite, stated in Constraints.
- [x] Add a per-worker timeout, or drop "timed out" from AC03?: drop it here; a timeout would be a separate proposal.

## History

- 2026-12-22: Created (v0.32 plan item E6).
- 2026-12-22: Revised after spec review: timing file option, write and read rules, one list per suite, no timeout, owner answers.
- 2026-12-22: Amended (owner decision 2026-12-22): the 10-slowest list is printed only when the `CI` environment variable is set; without it nothing is measured or printed.
- 2026-12-22: SLOW-TESTS-AC01, SLOW-TESTS-AC02, SLOW-TESTS-AC04 amended: Owner decision 2026-12-22: slowest list only when CI is set
- 2026-12-24: Done (full lane); change note changes/2026-12-24-slow-tests.md.
