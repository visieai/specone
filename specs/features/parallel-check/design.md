# Design: Two make check runs in one folder both pass (PARALLEL-CHECK)

## Host plan

None.

## Approach

The `make coverage` recipe stays in the Makefile as one shell command (lines
joined with `\`), as the amended spec asks (owner decision 2026-12-22). It
makes one folder per run with `mktemp -d` (under `$TMPDIR` or `/tmp`), sets
`trap` to delete it on `EXIT`, `INT` and `TERM` (INT and TERM also exit 130
and 143) before any other step, and runs, chained with `&&`, per part
(`$(CLI)` with the `*/guard.py` 90% floor, then `$(REVIEW)`): `coverage
erase`, `par_tests.py --coverage .`, `coverage combine -q`, `coverage report`
and the floor, every step with `COVERAGE_FILE=<folder>/<part>/.coverage`; the
CLI part also sets `COVERAGE_RCFILE` to its `pyproject.toml` as an absolute
path (GUARD-COVERAGE). The `&&` chain stops at the first failing step and its
status is the target's. Tests run the real target with `make -C <repo>
coverage CLI=<fixture> REVIEW=<fixture> BIN=<wrappers>/`, so no copy can
drift. `scripts/coverage_run.py` and its tests are deleted: no AC needs them.
Rejected: keeping the Python script (owner decision). Risk: a SIGKILL leaves
the temp folder (accepted in the spec).

## Files to change

| File | Change | ACs |
|---|---|---|
| `Makefile` | `coverage` recipe: `mktemp -d`, `trap`, data files in the run folder | AC01, AC03 |
| `scripts/coverage_run.py` | deleted | AC01 |
| `plugin/cli/tests/test_parallel_check.py` | tests run the real Makefile recipe on fixtures | AC01, AC02, AC03 |
| `plugin/cli/tests/test_guard_coverage.py` | recipe checks read the Makefile again (spec Constraint) | AC01 |
| `plugin/cli/tests/test_test_hygiene.py` | `make coverage` strictness read from the Makefile | AC01 |
| `plugin/cli/tests/test_test_fast.py` | coverage-run check read from the Makefile | AC01 |
| `specs/features/guard-coverage/spec.md` | History line (already added with the amend) | AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| coverage.py `COVERAGE_FILE`, `COVERAGE_RCFILE`, `erase`, `combine -q`, `report --include --fail-under` | 7.18.0 | `.venv/bin/python -m coverage --version`; same commands the Makefile already runs |
| `mktemp -d`, `trap ... EXIT INT TERM` | POSIX sh (macOS bash 3.2 as sh, Linux dash) | `man mktemp`, POSIX `trap`; macOS and Linux only (spec) |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for PARALLEL-CHECK-AC01, AC02, AC03 (covers: PARALLEL-CHECK-AC01, PARALLEL-CHECK-AC02, PARALLEL-CHECK-AC03)
- [x] 1.2 Add `scripts/coverage_run.py` (covers: PARALLEL-CHECK-AC01, PARALLEL-CHECK-AC02, PARALLEL-CHECK-AC03; reuse: `run_all` (scripts/par_tests.py:94) as the measured run)
- [x] 1.3 Makefile `coverage` target calls the script (covers: PARALLEL-CHECK-AC01; new pattern: the target's recipe moves into the new script)
- [x] 1.4 Point the GUARD-COVERAGE, TEST-HYGIENE and TEST-FAST recipe checks at the script; GUARD-COVERAGE History line (covers: PARALLEL-CHECK-AC01; reuse: `make_recipe` (plugin/cli/tests/test_test_hygiene.py:285))
- [x] 2.1 Rewrite the tests for the amended ACs: fixture runs of the real Makefile `coverage` recipe; GUARD-COVERAGE, TEST-HYGIENE and TEST-FAST checks read the Makefile recipe (covers: PARALLEL-CHECK-AC01, PARALLEL-CHECK-AC02, PARALLEL-CHECK-AC03)
- [x] 2.2 Makefile `coverage` recipe with `mktemp -d` and `trap`; delete `scripts/coverage_run.py` (covers: PARALLEL-CHECK-AC01, PARALLEL-CHECK-AC02, PARALLEL-CHECK-AC03; reuse: `check` recipe's `mktemp -d` (Makefile:60))
