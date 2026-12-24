---
id: PARALLEL-CHECK
title: Two make check runs in one folder both pass
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [GUARD-COVERAGE, TEST-FAST, CI-DEDUP]
last_reviewed: 2026-12-24
---

# Two make check runs in one folder both pass

## Purpose

`make coverage` keeps its coverage data at fixed paths: `plugin/cli/.coverage` and `review/.coverage`. Two runs at once in one folder erase, merge or delete each other's data, so one fails or reports wrong coverage. In the v0.31.0 batch this forced a second worktree. This change gives each run its own data folder, made with `mktemp -d` and removed by a shell `trap`, so two `make check` runs in one folder both pass.

## Users and scenarios

- Two specs verify at once in one worktree; both `make check` runs report their own coverage and pass.

## Requirements

- When `make coverage` runs, the system shall write, combine and report coverage data in a folder of its own, for the CLI and the review parts.
- When the run ends, pass or fail, the system shall delete that folder.

## Acceptance criteria

### PARALLEL-CHECK-AC01: Each run uses its own coverage data folder

- **Given** the `Makefile` `coverage` target, whose recipe is one shell command (lines joined with `\`)
- **When** it runs
- **Then** it makes one new temporary folder per run with `mktemp -d`, under the system temp folder, and sets `trap` to remove it on `EXIT`, `INT` and `TERM` before any other step
- **And** it sets `COVERAGE_FILE` to `<folder>/cli/.coverage` for the CLI part and `<folder>/review/.coverage` for the review part, so each `combine` reads only its own part's files
- **And** `coverage erase`, the test run, `combine` and every `report` use that path; nothing is written to `plugin/cli/.coverage` or `review/.coverage`
- **And** a child `specone` process started by a test (`patch = ["subprocess"]`) writes its data inside the run's folder, never in the repo
- **And** a fixture run below 90% overall, or with `guard.py` below 90%, exits non-zero exactly as before (D0025, GUARD-COVERAGE)

### PARALLEL-CHECK-AC02: Two runs at once both pass

- **Given** a fixture project whose test sleeps 1 second and whose expected total coverage is N% (stated in the test)
- **And** stray `.coverage` and `.coverage.*` files left in the project folder from an older run
- **When** two runs of the `coverage` recipe start within 0.2 s of each other (the test runs the real Makefile recipe on the fixture, its paths given as make variables)
- **Then** both exit 0 and both report exactly N%
- **And** the stray files are neither read nor deleted, and no new file appears in the project folder

### PARALLEL-CHECK-AC03: The folder is removed on every exit

- **Given** a coverage run
- **When** it ends with passing tests, failing tests, a failing `coverage combine` or `report`, or a coverage floor miss
- **Then** the `trap` deletes its temporary folder, and the exit status is the status of the first failing step (0 when none failed)
- **And** after the first failing step no later step runs (as today), except the folder clean-up; a CLI test failure skips the review part
- **And** when the run's process group gets INT or TERM (as Ctrl-C sends), the folder is deleted once the running step has stopped, and the exit status is non-zero; a test sends TERM to the process group of a fixture run and checks that the folder is gone

## Constraints and non-goals

- Amends GUARD-COVERAGE's Constraint "the review Action's coverage is unchanged": the review data file moves to the run's temporary folder. Its tests in `plugin/cli/tests/test_guard_coverage.py` that pin the data path and the review recipe lines change with it. GUARD-COVERAGE gets a History line. TEST-FAST is not changed: its `check` recipe already uses its own `mktemp -d`.
- The recipe stays in the Makefile as one shell command with `mktemp -d` and `trap` (owner decision 2026-12-22): no Python script and no signal handling of its own. The AC02 and AC03 tests run that recipe, so no copy can drift.
- Stop at the first failure, as today (owner decision). Reason: one fast signal; CI shows the full picture.
- Coverage data is deleted after the run (owner decision). For line detail or `coverage html`, run coverage by hand.
- A signal sent only to the shell (not its process group) waits for the running step to end before the trap runs; SIGKILL leaves the temporary folder behind. It is under the system temp folder, never under the repo, and no other run reads it.
- If the temporary folder cannot be made (temp folder missing or full), the target exits non-zero before any test runs and prints the error.
- Old `plugin/cli/.coverage*` and `review/.coverage*` files are left as they are (git ignores them) and are never read.
- Other shared writes of `make check`: `.ruff_cache`, `.mypy_cache` and `__pycache__`. ruff, mypy and Python replace these files atomically, so concurrent runs are safe. Left unchanged; checked by running two `make check` runs at once in this repo, recorded in the change note.
- macOS and Linux only. Windows is out of scope: Windows CI runs `scripts/par_tests.py` without make (`.github/workflows/ci.yml`), and this change does not touch that path. The Makefile keeps LF line endings.
- CI runs one `check` per job, so CI results do not change.
- No new dependency.

## Glossary

- **`COVERAGE_FILE`**: the environment variable naming the data file coverage.py reads and writes.
- **Combine**: merging the per-process `.coverage.*` files into one data file, then deleting them.
- **Floor**: the minimum coverage percent below which the run fails (90%, D0025).
- **Worktree**: a second checkout of the repo in another folder.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-22: Created (v0.32 plan item B4).
- 2026-12-22: Spec review applied: recipe moves to one script; separate data folders; stop at first failure; data deleted; signals, stray files, caches and Windows named.
- 2026-12-22: Amended (owner decision 2026-12-22): the recipe stays in the Makefile with `mktemp -d` and a shell `trap`; no `scripts/coverage_run.py`; AC03 says what a trap gives for INT and TERM.
- 2026-12-22: PARALLEL-CHECK-AC01, PARALLEL-CHECK-AC02, PARALLEL-CHECK-AC03 amended: Owner decision 2026-12-22: Makefile mktemp -d and shell trap, no Python script
- 2026-12-24: Done (full lane); change note changes/2026-12-24-parallel-check.md.
