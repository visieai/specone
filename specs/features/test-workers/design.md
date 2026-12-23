# Design: Test workers fit the machine (TEST-WORKERS)

## Host plan

None.

## Approach

`scripts/par_tests.py` gets the worker choice in one place:

- `whole(text)`: a stripped value of ASCII digits only, 1 or more, else
  `ValueError` (rejects `0`, `2.5`, `two`, `٣`, `-1`).
- `--jobs` uses an argparse `type` built on `whole`; a bad value raises
  `ArgumentTypeError`, so argparse prints its usage line and
  `argument --jobs: must be a whole number of 1 or more, got '0'`, exit 2.
  Default `None`: with a flag the variable is never read (AC01).
- `pick_jobs(environ)` (no flag): a non-blank `SPECONE_TEST_JOBS` is parsed
  with `whole`; a bad one raises `JobsError` with
  `SPECONE_TEST_JOBS must be a whole number of 1 or more, got '<value>'`.
  Else, with `CI` set and non-empty, `default_jobs()` and no load read. Else
  `os.getloadavg()[0]`; `AttributeError` (Windows) or `OSError` gives
  `default_jobs()`. Otherwise `max(1, cpus - int(load))`. It returns the
  count and a note `load 8.4 on 10 CPUs` only when the load lowered it.
- `report` / `run_work` / `run_all` / `run_modules` take `note=None`; the
  summary reads `2 workers (load 8.4 on 10 CPUs)` with a note, as today
  without one.
- `main`: a `JobsError` prints `par_tests: <message>` to stderr and returns 2
  before any test runs.

`scripts/test_spec.py` calls `pick_jobs()` first; a `JobsError` prints
`test-spec: <message>` and exits 2 before finding or running modules.

`CONTRIBUTING.md`'s `make test` row names `SPECONE_TEST_JOBS` and the load
rule. The spec's `test` field stays (changing it stales the approval);
red and green pass `--cmd "make -C ../.. test-spec SPEC=TEST-WORKERS"`. The TEST-FAST test of `main([])` pins `CI=1` (it compared with the CPU
count) and expects `note=None`.

Rejected: a make variable (the environment already passes through), an
`auto` value and a `--load` flag (out of scope).

## Files to change

- `scripts/par_tests.py`, `scripts/test_spec.py`, `CONTRIBUTING.md`
- `plugin/cli/tests/test_test_workers.py` (new), `plugin/cli/tests/test_test_fast.py` (one assertion)

## Tasks

1. Worker choice and summary note in `par_tests.py`; `test_spec.py` uses it (TEST-WORKERS-AC01, TEST-WORKERS-AC02, TEST-WORKERS-AC03).
2. CONTRIBUTING row.
