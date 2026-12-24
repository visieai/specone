---
id: GUARD-COVERAGE
title: Coverage counts the guard hook run as a separate process
status: active
owner: akmamun
app: cli
code: [Makefile, plugin/cli/pyproject.toml]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: []
last_reviewed: 2026-12-09
---

# Coverage counts the guard hook run as a separate process

## Purpose

`make check` measures branch coverage with a 90% floor. The guard hook
(`specone guard`, `guard.py`) is tested mostly by running it as a separate
process, as Claude Code does, and coverage does not count code run in a
child process, so `guard.py` shows about 29% although it is well tested. A
real gap in a security module could hide behind that number. This change
counts child processes, then adds tests only where the guard is really
uncovered.

## Acceptance criteria

### GUARD-COVERAGE-AC01: Child processes count toward coverage

- **Given** the CLI test suite
- **When** `make check` measures coverage
- **Then** code run in child `specone` processes started by any test is
  counted (combined before the report), `guard.py`'s reported branch coverage
  rises above 80% from about 29%, the overall 90% floor still passes, and no
  stray `.coverage.*` files remain

### GUARD-COVERAGE-AC02: The guard has its own floor

- **Given** the combined coverage data
- **When** `make check` runs
- **Then** it fails when `guard.py`'s branch coverage is below 90%
  (`coverage report --include=*/guard.py --fail-under=90`), and new tests for
  real gaps name the HUMAN-ONLY or SECRET-GUARD AC they prove

## Constraints and non-goals

- Uses `coverage`'s subprocess support at the pinned version; if that version
  lacks it, stop and ask (a version bump is a dependency change).
- Child processes find the coverage config and data file through absolute
  paths set by the Makefile.
- No change to the guard's behaviour; the review Action's coverage is
  unchanged.

## History

- 2026-12-09: Created (owner: "also other fixes do"; follow-ups from the 2026-12-09 audits).
- 2026-12-09: Spec review applied: a stated guard.py minimum and a per-file floor in make check, combine step, no stray files, version check.
- 2026-12-09: Done (quick lane); change note changes/2026-12-09-guard-coverage.md.
- 2026-12-22: PARALLEL-CHECK moved the `make coverage` recipe into `scripts/coverage_run.py`; both parts' data files now live in the run's temporary folder, which amends the Constraint "the review Action's coverage is unchanged" (its steps are unchanged).
- 2026-12-22: Changed by PARALLEL-CHECK (owner decision 2026-12-22): the recipe stays in the Makefile with `mktemp -d` and a shell `trap`, not in `scripts/coverage_run.py`; the data files still live in the run's temporary folder. AC text unchanged. No AC changed.
