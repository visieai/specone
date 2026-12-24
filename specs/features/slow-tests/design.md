# Design: The test run names its 10 slowest tests; every re-run is written down (SLOW-TESTS)

## Host plan

None.

## Approach

`scripts/strict_tests.py` takes a new `--timing-file PATH` option (removed from
argv before `unittest.main`). `StrictResult` records `time.perf_counter()` in
`startTest` and, after the leak check and `super().stopTest`, appends
`<test id> <seconds>\n` to that file in UTF-8 (open, write, close per line, so
each line is flushed when its test ends). The worker creates the file empty at
start, so a module with no tests leaves an empty file. Any `OSError` on the
file is ignored. Without the option nothing is written; nested runs never get
the option, so they never write into the outer file.

`scripts/par_tests.py`: `run_work` makes one `tempfile.mkdtemp` folder per
run, gives each worker its own file (`worker_command(..., timing=...)`), and
after the summary prints the list; a `finally` block removes the folder with
`shutil.rmtree(..., ignore_errors=True)`. `run_module` keeps its 3-argument
call (tests fake it); the worker's file is handed over per pool thread.
`timing_lines(data)` parses one file: any line ending, a line without a
closing newline (partial) or a broken line is skipped. `print_slowest(runs)`
names each module with a missing file, then prints `10 slowest tests:` and
up to 10 `<s.ss>s <project>: <test id>` lines, slowest first, ties by test
ID, or `10 slowest tests: none recorded`.

Amended (owner decision 2026-12-22): all of this happens only when the `CI`
environment variable is set and non-empty, as GitHub Actions sets it. Without
it `run_work` makes no folder, names no timing file and prints no list, so
the output is exactly as before this spec.

`CONTRIBUTING.md` item 2 gets the re-run rule (AC04), pointing to the list in
the CI log or `CI=1 make test`.

Rejected: an environment variable for the file (nested runs would inherit it);
`unittest --durations` (Python 3.12+, and per process only).

## Files to change

| File | Change | ACs |
|---|---|---|
| scripts/strict_tests.py | `--timing-file` option, per-test wall time lines | SLOW-TESTS-AC01 |
| scripts/par_tests.py | temp folder per run, timing file per worker, slowest list, missing names | SLOW-TESTS-AC02, SLOW-TESTS-AC03 |
| CONTRIBUTING.md | re-run rule in item 2 | SLOW-TESTS-AC04 |
| plugin/cli/tests/test_slow_tests.py | new tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| unittest TextTestResult startTest/stopTest, tempfile.mkdtemp, shutil.rmtree(ignore_errors) | Python 3.11+ stdlib | stdlib docs; already used in scripts/ |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for SLOW-TESTS-AC01..AC04 (covers: SLOW-TESTS-AC01, SLOW-TESTS-AC02, SLOW-TESTS-AC03, SLOW-TESTS-AC04; reuse: load, make_project, quiet (plugin/cli/tests/test_test_fast.py:57))
- [x] 1.2 `--timing-file` in strict_tests.py (covers: SLOW-TESTS-AC01; reuse: StrictResult (scripts/strict_tests.py:48))
- [x] 1.3 Timing folder, list and missing names in par_tests.py (covers: SLOW-TESTS-AC02, SLOW-TESTS-AC03; reuse: run_work (scripts/par_tests.py:107))
- [x] 1.4 Re-run rule in CONTRIBUTING.md item 2 (covers: SLOW-TESTS-AC04; new pattern: rule text, no code)
- [x] 2.1 Tests for the amended ACs: the list, the timing files and the timing folder only when `CI` is set and non-empty; with `CI` unset or empty the output is as before; CONTRIBUTING.md points to the CI log or `CI=1 make test` (covers: SLOW-TESTS-AC01, SLOW-TESTS-AC02, SLOW-TESTS-AC04)
- [x] 2.2 `par_tests.py` names timing files and prints the list only with `CI` set; CONTRIBUTING.md item 2 text (covers: SLOW-TESTS-AC01, SLOW-TESTS-AC02, SLOW-TESTS-AC04; reuse: run_work (scripts/par_tests.py:107))
