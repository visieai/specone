---
id: CI-FAST
title: Faster CI with no duplicate runs
status: draft
owner: akmamun
app: cli
code: [.github/workflows/ci.yml, README.md, specs/features/ci-hygiene/spec.md, specs/features/cli-windows/spec.md]
tests: []
depends_on: [CI-HYGIENE, CLI-WINDOWS, TEST-FAST]
last_reviewed: 2026-12-18
---

# Faster CI with no duplicate runs

## Purpose

Every change to specone waits for CI. The macOS and Windows test jobs set
that wait. Windows takes 14 to 16 minutes and macOS 7 to 11. Each runs the
test suites in one process, while Linux already uses one worker per test
file (TEST-FAST). CI also runs three times for one change: on the pull
request, in the merge queue, and again on the push to `main`. The merge
queue has already tested the exact commit that lands. This spec makes the OS
jobs use the parallel runner, caches pip downloads, and drops the repeated
run on `main`.

## Users and scenarios

- A contributor opens a pull request and gets every check result sooner.
- The owner merges through the merge queue; the commit that lands is not
  tested a third time.

## Requirements

- When the `os-tests` job runs its tests, the system shall run both suites
  with `scripts/par_tests.py`.
- When a CI job installs the dev tools, the system shall cache pip
  downloads.
- When a commit is pushed to `main`, the system shall not start the `ci`
  workflow.

## Acceptance criteria

### CI-FAST-AC01: The OS jobs run the tests in parallel

- **Given** `.github/workflows/ci.yml`
- **When** the `os-tests` job is read
- **Then** its test step runs `scripts/par_tests.py` for `plugin/cli` and
  `review`, and runs no `python -m unittest discover`
- **And** the step keeps its `if: needs.changes.outputs.code != 'false'`
  condition, and the job keeps its matrix, name, Python 3.11 and the
  `--require-hashes` install of `requirements-dev.txt`
- **And** on the pull request that makes this change, both `os-tests` jobs
  end green and their log shows the `par_tests.py` summary line
  (`OK: <n> modules, <n> tests, <n> workers`)

### CI-FAST-AC02: pip downloads are cached

- **Given** `.github/workflows/ci.yml`
- **When** its jobs are read
- **Then** every `actions/setup-python` step in a job that installs
  `requirements-dev.txt` (`check`, `os-tests`) has `cache: pip` and
  `cache-dependency-path: requirements-dev.txt`
- **And** the `changes` and `mass` jobs have no `cache:` key, and every
  install still uses `--require-hashes`

### CI-FAST-AC03: No CI run on a push to main

- **Given** `.github/workflows/ci.yml`
- **When** its `on:` triggers are read
- **Then** they are `pull_request` to `main` and `merge_group`, and there is
  no `push` trigger
- **And** the README CI badge links to the `merge_group` runs
  (`badge.svg?event=merge_group`), not to `?branch=main`
- **And** `.github/workflows/release.yml` still runs its own checks on a
  `v*` tag (unchanged)

## Constraints and non-goals

- This spec replaces two parts of the approved CLI-WINDOWS-AC03: the OS
  jobs no longer run on a push to `main` (the merge queue covers it), and
  they run the tests with `scripts/par_tests.py` instead of
  `python -m unittest`. The rest of that AC stays: both OSes, Python 3.11,
  hashed dev tools, and a failed job fails the run. As CI-HYGIENE did,
  CLI-WINDOWS gets a History line and its AC text stays as approved; the
  owner approves this change with CI-FAST (D0034).
- This spec also replaces the CI-HYGIENE constraint "No change to the CI
  triggers": the `push` trigger is removed. The required check names are
  unchanged, a docs-only pull request still reports the `os-tests` checks,
  and CI-HYGIENE-AC03 still holds for `merge_group` (its `push` example no
  longer occurs). CI-HYGIENE gets a History line.
- Precondition: branch protection on `main` requires the merge queue
  (checked 2026-12-18, rule `merge_queue`), so no commit lands untested. A
  direct push to `main` is not tested by CI; that is a repository setting
  outside this spec.
- `par_tests.py` runs with the strict settings of `make test` (`-X dev`,
  ResourceWarning fatal). If that finds a macOS- or Windows-only warning,
  the fix is part of this spec and its files are added to `code:` during
  the build.
- A cache miss or a cache service error never fails a job; pip then
  downloads as before. Cached downloads are still checked by `--require-hashes`;
  a wheel pip built locally from an sdist is reused from the cache unchecked
  (low risk: caches are scoped per pull request ref and the token is
  read-only).
- Default: worker count is `par_tests.py`'s default (`os.cpu_count()`).
- No fixed time target: the change note records the `os-tests` job times
  for macOS and Windows before and after.
- No new dependency: `cache: pip` is a built-in option of
  `actions/setup-python`.
- Non-goal: running the OS jobs only in the merge queue (owner kept them on
  pull requests, 2026-12-18).
- Non-goal: changing the release workflow (RELEASE-GUARD).

## Glossary

- **Merge queue**: GitHub's `merge_group` event; it tests a pull request
  merged onto the latest `main` before the commit lands.
- **os-tests**: the CI job that runs both test suites on macOS and Windows.
- **Parallel runner**: `scripts/par_tests.py`; it runs each test file in its
  own worker process (TEST-FAST-AC02).
- **pip cache**: downloaded packages kept between CI runs, so pip does not
  download them again.

## Open questions

## History

- 2026-12-18: Created.
