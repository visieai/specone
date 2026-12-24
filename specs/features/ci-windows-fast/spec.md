---
id: CI-WINDOWS-FAST
title: Faster Windows CI: one queue, biggest first, more workers
status: active
owner: akmamun
app: cli
code: [scripts/par_tests.py, .github/workflows/ci.yml]
tests: [plugin/cli/tests/test_ci_windows_fast.py]
depends_on: [CI-FAST, TEST-FAST]
last_reviewed: 2026-12-24
---

# Faster Windows CI: one queue, biggest first, more workers

## Purpose

The Windows test job takes about 10 minutes (test step 558 s with 4 workers) while the other jobs take 3 to 5, on every PR and merge-queue run. `scripts/par_tests.py` queues all CLI modules before any review Action module, so the slowest module of all (`review/tests/test_eval_suite.py`, 112 s locally) starts last and the job waits for it alone. The tests mostly wait on child processes, so more workers than cores also help.

## Users and scenarios

- A contributor opens a PR; the Windows job ends near the other jobs instead of 5 minutes after them. Every test still runs on Windows.

## Requirements

- When par_tests runs several projects, the system shall run their modules in one queue, biggest file first across all projects.
- When CI runs the Windows test job, the system shall use 8 workers.

## Acceptance criteria

### CI-WINDOWS-FAST-AC01: One queue across projects, biggest first

- **Given** two temporary project folders A and B, where B has a test file bigger than every test file of A
- **When** `par_tests.work_list([A, B])` builds the work list
- **Then** it returns `(project, module)` pairs of both projects ordered by file size, biggest first, ties by project-relative POSIX path, so B's big module comes before A's small ones; `run_all` runs each module in its own project folder with that project's `src` on `PYTHONPATH`; `discover(project)` keeps its result; a project with no test files still exits 1 with "par_tests: no test files found"

### CI-WINDOWS-FAST-AC02: The Windows test jobs use 8 workers

- **Given** `.github/workflows/ci.yml`
- **When** the `os-tests` job runs the suites
- **Then** its test command passes `--jobs 8 --shard <n>/2` on the `windows-latest` entries and neither elsewhere (the default, one per CPU, the whole list), and still lists `plugin/cli` and `review` (CI-SPEED-AC03)

## Constraints and non-goals

- Replaces, for the Windows `os-tests` job only, CI-FAST's constraint "worker count is par_tests.py's default"; CI-FAST gets a History line.
- No test is skipped or moved off Windows (owner, 2026-12-22: more workers plus biggest first; 8 workers on the Windows job).
- The gain is measured on the PR's Windows run against the CI-FAST baseline (test step 558 s, run 50878659020) and written in the change note; no time target is an AC.
- `make test` keeps one worker per CPU; no new dependency. Tests: `plugin/cli/tests/test_ci_windows_fast.py`.

## Glossary

- **os-tests**: the CI job that runs the suites on Windows and macOS (CI-FAST).
- **par_tests**: `scripts/par_tests.py`, which runs each test module in its own process, in parallel.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-21: Created.
- 2026-12-22: Done (full lane); change note changes/2026-12-22-ci-windows-fast.md.
- 2026-12-23: To be amended by TEST-WORKERS: the Constraint "`make test` keeps one worker per CPU" becomes one per CPU minus the load, or `SPECONE_TEST_JOBS`; CI is unchanged.
- 2026-12-23: Amended by CI-SPEED-AC03: CI-WINDOWS-FAST-AC02: the Windows test step also passes `--shard <n>/2`, on 2 runners. Applies only through `specone amend` after the owner approves CI-SPEED. AC text unchanged.
- 2026-12-23: CI-WINDOWS-FAST-AC02 amended by CI-SPEED-AC03: the Windows test step also passes `--shard <n>/2`, on 2 runners.
- 2026-12-23: CI-WINDOWS-FAST-AC02 amended: CI-SPEED-AC03: the Windows test step also passes --shard <n>/2, on 2 runners
- 2026-12-24: Done (full lane); change note changes/2026-12-24-ci-windows-fast.md.
