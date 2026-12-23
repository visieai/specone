# Design: One local release check runs the CI checks that can run before the release push (RELEASE-CHECK)

## Host plan

None.

## Approach

A new stdlib script `scripts/release_check.py` holds the logic; the
`Makefile` target `release-check` only calls it with `--bin "$(BIN)" --py "$(PY)"`
(no `$(MAKE)` in the recipe, so `make -n release-check` prints the call
without running it). The script:

1. Runs `git status --porcelain` once, before any part, and keeps the dirty
   paths, or a `dirty-tree check skipped: <reason>` line when `git` is
   missing or the folder is not a work tree.
2. Makes one `tempfile.mkdtemp` folder and runs the five parts one after
   another (`make check BIN= PY=`, `make mass PY=`, `make tool-check PY=`,
   `dist.py skills --check`, `dist.py releases --check`, the last two with
   `PYTHONPATH=plugin/cli/src`), each with stdout and stderr in its own log.
   Two parts follow (amended 2026-12-23): `release_check.py --changelog`,
   which names every spec added since the previous tag and past
   implementing that `CHANGELOG.md` does not name, and `release-eval`.
   A part that cannot start counts as failed, with the error in its log.
3. Prints the failed parts' logs in full, then one `<part>: ok|FAILED` line per
   part, then the dirty-tree warning or skip line last. Exits 1 when any
   part failed, else 0; the dirty tree never changes the exit code.
4. On Ctrl-C (`KeyboardInterrupt`) it stops the running part, prints no
   summary and exits 130. A `finally` deletes the log folder in every case.

`parts(bin, py)` returns the commands, so tests can check order and arguments
and run `main` with stubbed parts. `CONTRIBUTING.md` release bullets get the
rule (AC04).

Rejected: the whole flow in POSIX `sh` in the Makefile (hard to test the
Ctrl-C and missing-tool cases; `check` already shows the sh pattern is long).

## Files to change

| File | Change | ACs |
|---|---|---|
| scripts/release_check.py | new: run the parts, logs, summary, dirty tree, Ctrl-C | RELEASE-CHECK-AC01, RELEASE-CHECK-AC02, RELEASE-CHECK-AC03 |
| Makefile | `release-check` target calling the script | RELEASE-CHECK-AC01 |
| CONTRIBUTING.md | release bullets: run, re-run clean, record in PROGRESS | RELEASE-CHECK-AC04 |
| plugin/cli/tests/test_release_check.py | new tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib `subprocess`, `tempfile`, `shutil`, `signal` | Python 3.11+ | stdlib docs; already used in scripts/par_tests.py |
| GNU make `-n` | make 3.81+ | recipe lines without `$(MAKE)` are only printed |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for RELEASE-CHECK-AC01..AC04 (covers: RELEASE-CHECK-AC01, RELEASE-CHECK-AC02, RELEASE-CHECK-AC03, RELEASE-CHECK-AC04)
- [x] 1.2 `scripts/release_check.py` and the `release-check` Makefile target (covers: RELEASE-CHECK-AC01, RELEASE-CHECK-AC02, RELEASE-CHECK-AC03; reuse: per-run temp folder (scripts/par_tests.py:125))
- [x] 1.3 CONTRIBUTING.md release bullets (covers: RELEASE-CHECK-AC04; new pattern: docs text only)
