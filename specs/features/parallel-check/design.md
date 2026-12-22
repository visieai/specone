# Design: Two make check runs in one folder both pass (PARALLEL-CHECK)

## Host plan

None.

## Approach

A new stdlib script, `scripts/coverage_run.py`, holds the whole `make coverage`
recipe; the Makefile `coverage` target only calls it. Each run makes one
`tempfile.mkdtemp()` folder under the system temp folder and runs, per part
(`plugin/cli` as `cli` with the `*/guard.py` 90% floor, then `review`):
`coverage erase`, `par_tests.py --coverage .`, `coverage combine -q`,
`coverage report` and any per-file floor, all with
`COVERAGE_FILE=<folder>/<part>/.coverage` and `COVERAGE_RCFILE=<part>/pyproject.toml`
(absolute). Inherited `COVERAGE_*` variables are dropped for the steps. It stops
at the first failing step and returns its status; a `finally` deletes the
folder. INT/TERM raise inside the script, kill the running step's process group
(steps start in their own session) and exit 128+signal after the clean-up.
Parts are arguments (`PATH[=GLOB]`) so tests run fixture projects through the
same code. Rejected: a shell recipe with `mktemp`/`trap` in the Makefile (a test
would copy it and drift; the spec asks for one script). Risk: a SIGKILL leaves
the temp folder (accepted in the spec).

## Files to change

| File | Change | ACs |
|---|---|---|
| `scripts/coverage_run.py` | new: the coverage recipe, own temp folder, clean-up, signals | AC01, AC02, AC03 |
| `Makefile` | `coverage` target calls the script; `CLI_COV` removed | AC01 |
| `plugin/cli/tests/test_parallel_check.py` | new tests | AC01, AC02, AC03 |
| `plugin/cli/tests/test_guard_coverage.py` | recipe checks read the script's steps, not Makefile lines (spec Constraint) | AC01 |
| `plugin/cli/tests/test_test_hygiene.py` | `make coverage` strictness read through the script | AC01 |
| `plugin/cli/tests/test_test_fast.py` | coverage-run check read through the script | AC01 |
| `specs/features/guard-coverage/spec.md` | History line | AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| coverage.py `COVERAGE_FILE`, `COVERAGE_RCFILE`, `erase`, `combine -q`, `report --include --fail-under` | 7.18.0 | `.venv/bin/python -m coverage --version`; same commands the Makefile already runs |
| `tempfile.mkdtemp`, `shutil.rmtree`, `signal`, `subprocess.Popen(start_new_session=True)`, `os.killpg` | Python 3.11+ stdlib | Python docs; macOS and Linux only (spec) |

## New dependencies

None.

## Tasks

- [ ] 1.1 Write failing tests for PARALLEL-CHECK-AC01, AC02, AC03 (covers: PARALLEL-CHECK-AC01, PARALLEL-CHECK-AC02, PARALLEL-CHECK-AC03)
- [ ] 1.2 Add `scripts/coverage_run.py` (covers: PARALLEL-CHECK-AC01, PARALLEL-CHECK-AC02, PARALLEL-CHECK-AC03; reuse: `run_all` (scripts/par_tests.py:96) as the measured run)
- [ ] 1.3 Makefile `coverage` target calls the script (covers: PARALLEL-CHECK-AC01; new pattern: the target's recipe moves into the new script)
- [ ] 1.4 Point the GUARD-COVERAGE, TEST-HYGIENE and TEST-FAST recipe checks at the script; GUARD-COVERAGE History line (covers: PARALLEL-CHECK-AC01; reuse: `make_recipe` (plugin/cli/tests/test_test_hygiene.py:285))
