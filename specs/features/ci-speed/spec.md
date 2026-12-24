---
id: CI-SPEED
title: Faster CI: quick pull request checks, full OS tests in the merge queue
status: active
owner: akmamun
app: cli
code: [.github/workflows/ci.yml, scripts/par_tests.py, CONTRIBUTING.md]
test: make -C ../.. test-spec SPEC=CI-SPEED
tests: [plugin/cli/tests/]
depends_on: [CI-FAST, CI-HYGIENE, CI-DEDUP, CI-QUEUE-MACOS, CI-DOCS-FAST, CI-WINDOWS-FAST, CI-FETCH-TAGS, CI-CACHE, TEST-WORKERS, SLOW-TESTS]
last_reviewed: 2026-12-24
---

# Faster CI: quick pull request checks, full OS tests in the merge queue

## Purpose

Every pull request to `main` runs the full CI twice: once on `pull_request` and again in the merge queue (`merge_group`). Each job takes 3 to 10 minutes; the Windows tests are the longest at 9 to 10 minutes. Yet the 18 pull request runs of 2026-12-10 to 2026-12-22 took 4.5 to 41.7 minutes (median 10.4), and the 12 merge-queue runs took 7.1 to 15.3 minutes (median 10.1), mostly waiting for macOS and Windows runners. The merge-queue run tests the exact commit that lands, so the pull request run only needs fast feedback. This change runs only lint, types and the Linux tests on a pull request. macOS, Windows and the fixture, tool-check and benchmark steps run once, in the merge queue. The Windows tests split over 2 runners, and a new push to a pull request cancels its older run. Expected outcome: the median pull request CI time drops from 10.4 to 6 minutes or less; the median merge-queue time stays at 10 minutes or less, with each Windows runner done in 6 minutes or less.

## Users and scenarios

- A maintainer pushes to a pull request: `check (3.11)` and `check (3.15)` run the real checks; `os-tests` and `mass` report success in seconds on Linux, with their steps skipped.
- The maintainer pushes again before the run ends: the older pull request run is cancelled.
- The pull request enters the merge queue: every job runs in full, macOS on a macOS runner and the Windows tests on 2 Windows runners at once.

## Requirements

- When CI runs on `pull_request`, the system shall run the `check` job in full and run `os-tests` and `mass` on `ubuntu-latest` with every step after checkout skipped.
- When CI runs on any other event, the system shall run every job and step on its own runner OS.
- When `par_tests.py` gets `--shard K/N`, the system shall run only the K-th of N disjoint parts of the work list.
- When a newer run of the same pull request starts, the system shall cancel the older pull request run.
- While a run is a merge-queue run, the system shall never cancel it for a newer run.

## Acceptance criteria

### CI-SPEED-AC01: A pull request runs only the fast checks

- **Given** `.github/workflows/ci.yml`
- **When** its jobs are read
- **Then** the triggers are still `pull_request` to `main`, `merge_group` and a manual `workflow_dispatch` (CI-FAST-AC03, GUARD-WINDOWS-AC03), and the `check` job and its steps have no event condition, so it runs in full on both
- **And** `os-tests` runs on `ubuntu-latest` when `github.event_name` is `pull_request`, else on `matrix.os`; `mass` runs on `ubuntu-latest` always; neither has `needs` or a job-level `if:`, so their checks always report
- **And** every step after checkout in `os-tests` and `mass` has exactly `if: github.event_name != 'pull_request'`, so any event other than `pull_request` runs them (fail closed)
- **And** there is no `changes` job, `scripts/ci_changes.py` and its tests are deleted, and no `needs.changes` is left in the workflow

### CI-SPEED-AC02: The required checks report on both events

- **Given** the check names `check (3.11)`, `check (3.15)`, `mass`, `os-tests (macos-latest)`, `os-tests (windows-latest, 1)` and `os-tests (windows-latest, 2)`
- **When** the matrix of each job is read
- **Then** each name comes from exactly one job and matrix entry, on `pull_request` and on `merge_group` alike: `check` keeps `python: ["3.11", "3.15"]`; `os-tests` has the `include` entries `{os: macos-latest}`, `{os: windows-latest, shard: 1}` and `{os: windows-latest, shard: 2}`, no other matrix key and no `exclude`; neither job has a `name:` key
- **And** in a `merge_group` run the macOS entry runs on `macos-latest` (CI-QUEUE-MACOS-AC01 and CI-DOCS-FAST-AC01, amended) and both Windows entries on `windows-latest`

### CI-SPEED-AC03: The Windows tests split over 2 runners

- **Given** `scripts/par_tests.py` and its work list (CI-WINDOWS-FAST-AC01: biggest file first, ties by project-relative POSIX path)
- **When** it runs with `--shard K/N`
- **Then** it runs only the items at positions i (counted from 0) with `i % N == K - 1`, so shards 1 to N are disjoint, together they are the whole list, and the split is the same on every OS
- **And** without `--shard` it runs the whole list, as today; `--jobs`, `--coverage`, `SPECONE_TEST_JOBS` and the slowest-tests list (SLOW-TESTS) apply to the shard as to a whole run, and the summary line adds `shard K/N`
- **And** a value that is not `K/N` with whole numbers `1 <= K <= N`, or a shard with no test file, exits 2 before any test runs, with stderr naming `--shard` and the value
- **And** in `ci.yml` the Windows test step runs `python scripts/par_tests.py --jobs 8 --shard ${{ matrix.shard }}/2 plugin/cli review`, and the macOS step runs `python scripts/par_tests.py plugin/cli review` (CI-WINDOWS-FAST-AC02, amended)

### CI-SPEED-AC04: Older pull request runs are cancelled

- **Given** `.github/workflows/ci.yml`
- **When** its workflow-level `concurrency` is read
- **Then** its group is the workflow name plus the pull request number for `pull_request`, and the workflow name plus `github.run_id` for any other event, so every merge-queue run has its own group
- **And** `cancel-in-progress` is true only when `github.event_name` is `pull_request`, so a merge-queue run is never cancelled or held by another run

### CI-SPEED-AC05: The docs say where each check runs

- **Given** the `os-tests` and `mass` job comments in `ci.yml`, and `CONTRIBUTING.md`
- **When** they are read
- **Then** each says a pull request runs lint, types and the Linux tests, and the merge queue also runs macOS, Windows (2 shards), the fixture matrix, the tool check and the benchmark; each names CI-SPEED
- **And** `CONTRIBUTING.md` says the owner replaces the required check `os-tests (windows-latest)` with `os-tests (windows-latest, 1)` and `os-tests (windows-latest, 2)` in the branch protection of `main`

## Constraints and non-goals

- Amends approved ACs. Each gets a History line, and the amend applies only through `specone amend` after this spec is approved (D0034): CI-HYGIENE-AC01, AC02 and AC03 (the `changes` job and `scripts/ci_changes.py` are removed: every pull request now skips the OS steps, so the docs-only check has no use); CI-DEDUP-AC02 (`mass` no longer needs `changes`); CI-QUEUE-MACOS-AC01 and CI-DOCS-FAST-AC01 and AC02 (macOS runs on macOS in the merge queue and on Linux, steps skipped, on every pull request); CI-WINDOWS-FAST-AC02 (the Windows step adds `--shard`); CI-FETCH-TAGS-AC01 (its `os-tests` step takes AC01's condition); CLI-HARDENING-AC09 (the OS steps' condition is the event, not `changes`); CLI-WINDOWS-AC03 (the macOS and Windows tests run in the merge queue, not on a pull request).
- Not amended: CI-FAST-AC01 to AC03, CI-DEDUP-AC01 and AC03, CI-CACHE-AC01 and AC02 (the same OS and Python setups are still cached), TEST-WORKERS and SLOW-TESTS (they apply per shard).
- Owner step, outside the repo: before the pull request that makes this change enters the merge queue, the owner replaces `os-tests (windows-latest)` with the two shard names in the required checks of `main`. Until then the old name never reports and the queue waits. The merge-queue ruleset (response timeout 60 minutes) is unchanged.
- Residual risk, accepted by the owner: a pull request gets no macOS, Windows or fixture result before it is queued. A failure shows in the merge queue, which drops the pull request; the fix is pushed and queued again. A queued macOS job may wait for a free macOS runner (the reason for CI-QUEUE-MACOS); the queue's 60-minute response timeout covers the 15-minute waits seen so far.
- Why skipped steps and not a skipped job: a job skipped by a job-level `if:` does not expand its matrix, so `os-tests (macos-latest)` would never report and the pull request could not enter the queue. Running on Linux with skipped steps keeps every check name reporting in seconds (the CI-DOCS-FAST pattern).
- Similar tools: GitHub's merge-queue docs require the `merge_group` trigger and say the queue waits for the required checks to report. Large projects (Rust with bors, many merge-queue users) run the full OS matrix only in the queue. pytest-split and Jest `--shard` split tests over runners; specone splits by position over the size-sorted list (round robin), with no stored timing file to keep. Keep it simple: 2 fixed shards.
- `review-smoke`, `release.yml` and `cache-warm.yml` are unchanged.
- No new dependency; standard library only.
- Tests: 1-2 per Then/And clause; read `ci.yml` with the helpers the existing CI tests use; no layout checks.
- Measure, after merge and not by a test: `gh run list --workflow ci.yml --event pull_request --limit 20 --json createdAt,updatedAt` gives the median pull request time (target 6 minutes or less; baseline 10.4); `--event merge_group` gives the merge-queue median (target 10 minutes or less; baseline 10.1); `gh run view <id> --json jobs` gives each Windows shard's time (target 6 minutes or less; baseline 9 to 10 on one runner).

## Glossary

- **Merge queue**: GitHub's queue that tests a pull request on the latest `main` (event `merge_group`) before it merges.
- **Required check**: a check name that branch protection must see pass before a merge.
- **Shard**: one of N disjoint parts of the test work list, run on its own runner.
- **Work list**: the `(project, module)` pairs `par_tests.py` runs, biggest file first.

## Open questions

## History

- 2026-12-23: Created (owner decision 2026-12-23: light pull request run with lint, types and Linux tests; macOS, Windows and fixture tests once in the merge queue; Windows tests on 2 runners; stale runs cancelled).
- 2026-12-24: Done (full lane); change note changes/2026-12-24-ci-speed.md.
- 2026-12-24: CI-SPEED-AC01 amended: GUARD-WINDOWS-AC03 adds a manual workflow_dispatch trigger so the Windows and macOS tests can run on a branch before the merge queue (owner: all fixes in v0.32)
- 2026-12-24: Done (full lane), amended AC01; change note changes/2026-12-24-ci-speed-2.md.
