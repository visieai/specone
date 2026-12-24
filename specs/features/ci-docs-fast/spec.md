---
id: CI-DOCS-FAST
title: A docs-only pull request runs the macOS check on Linux
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [CI-QUEUE-MACOS, CI-HYGIENE, CI-DEDUP, CI-FAST, CI-CACHE]
last_reviewed: 2026-12-24
---

# A docs-only pull request runs the macOS check on Linux

## Purpose

Branch protection requires the `os-tests (macos-latest)` check in `.github/workflows/ci.yml`. On a docs-only pull request (`scripts/ci_changes.py` gives `code=false`) every step after checkout is skipped, yet the job still waits for a free macOS runner. On PR #150 (docs only) it waited 15 minutes for a macOS runner with every test step skipped. In the merge queue the macOS entry already runs on `ubuntu-latest` (CI-QUEUE-MACOS-AC01). This spec does the same for a docs-only pull request, so the check reports in seconds; a pull request that changes code still runs on macOS, and any doubt still means code. CI-SPEED later extended this to every pull request: all `os-tests` entries run on Linux with their steps skipped, and the merge queue runs each on its own OS.

## Users and scenarios

- A maintainer opens a pull request: all required checks report without a macOS or Windows runner.
- The pull request enters the merge queue: the macOS entry runs on macOS and the Windows shards on Windows.

## Requirements

- When a pull request runs CI, the system shall run every `os-tests` entry on `ubuntu-latest` with its steps after checkout skipped (CI-SPEED-AC01).
- When the workflow runs in the merge queue or on any other event, the system shall run each entry on its `matrix.os`.

## Acceptance criteria

### CI-DOCS-FAST-AC01: The OS runner follows the event

- **Given** `.github/workflows/ci.yml`
- **When** its `os-tests` job is read
- **Then** its `runs-on` is exactly `${{ github.event_name == 'pull_request' && 'ubuntu-latest' || matrix.os }}` (whitespace normalized)
- **And** the runner and the step conditions (`github.event_name != 'pull_request'`) read the same event check, so they always agree
- **And** evaluated for each case, it gives: `pull_request` → `ubuntu-latest` for every entry, every step after checkout skipped
- **And** `merge_group` or any other event → `matrix.os` (`macos-latest`, and `windows-latest` for both Windows shards), steps run
- **And** `os-tests` has no `name:` key and no `exclude`, and `timeout-minutes` is unchanged, so the checks are still named `os-tests (macos-latest)`, `os-tests (windows-latest, 1)` and `os-tests (windows-latest, 2)` when they run on `ubuntu-latest` (CI-SPEED-AC01, CI-SPEED-AC02)

### CI-DOCS-FAST-AC02: The job says why

- **Given** the `os-tests` job
- **When** its comment is read
- **Then** the comment contains "pull request", "Linux" and "fail closed" (case-insensitive) and names CI-DOCS-FAST and CI-SPEED
- **And** it says the merge queue may wait for a free macOS runner (CI-SPEED-AC05)

## Constraints and non-goals

- CI-QUEUE-MACOS keeps its AC and Requirement text and gets a History line (owner decision, D0034: done ACs are frozen): "Changed by CI-DOCS-FAST (owner-approved, docs/proposals/2026-12-22-v032-plan.md C3): a docs-only pull request also runs the macOS entry on ubuntu-latest; test_ci_queue_macos.py now expects the CI-DOCS-FAST expression."
- The `runs-on` tests of CI-QUEUE-MACOS, CI-FAST (AC01) and CI-CACHE (AC02) are updated to the AC01 expression. CI-CACHE still reads both runners for the macOS entry (`macos-latest` and `ubuntu-latest`), so the warm-cache matrix check is unchanged. Any other `runs-on` that contains `github.` or `needs.` fails those tests (the `needs.` rejection is new in `test_ci_cache.py`). CI-FAST and CI-CACHE get a History line: tests changed, AC text unchanged.
- Since CI-SPEED there is no `changes` job and no `scripts/ci_changes.py` (CI-HYGIENE-AC01): the runner and the step conditions read only the event name, so they cannot disagree, and the merge queue runs every step (fail closed).
- `ci.yml` runs only on `pull_request` and `merge_group`. Adding `push` or `workflow_dispatch` would run every entry on its `matrix.os`. The triggers stay guarded by the CI-FAST-AC03 and CI-CACHE-AC01 tests (`on:` is only `pull_request` and `merge_group`).
- The Windows entries first stayed on `windows-latest` (owner decision, plan item C3 covered only macOS); CI-SPEED moved them to `ubuntu-latest` for pull requests, as AC01 says.
- The `check` and `mass` jobs, the `review-smoke` workflow, branch protection and the merge-queue ruleset are out of scope.
- Residual risk, accepted: a pull request runs no OS tests; the merge queue runs them before anything lands (CI-SPEED).
- Expected result, measured after merge (not by a test): on the next pull request every required check reports and each `os-tests` entry finishes in under 2 minutes.
- No new dependency.

## Glossary

- **Docs-only pull request**: one `scripts/ci_changes.py` reports with `code=false`.
- **Merge queue**: GitHub re-tests a pull request as a `merge_group` event before merging it.
- **Required check**: a check name that branch protection must see pass.
- **Runner**: the GitHub-hosted machine a job runs on.
- **Fail closed**: on any doubt, run the tests on macOS.
- **The `changes` job**: the CI job that runs `scripts/ci_changes.py` and outputs `code`.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-22: Created (v0.32 plan item C3).
- 2026-12-22: Revised after spec review: exact `runs-on` expression, all cases listed, check name kept, Windows reason, AC03 moved to Constraints (ID retired).
- 2026-12-23: Amended by CI-SPEED-AC01/AC05: CI-DOCS-FAST-AC01, CI-DOCS-FAST-AC02: `os-tests` runs on Linux for every pull request, not only docs-only ones, and on `matrix.os` in the merge queue; the matrix gains 2 Windows shards. Applies only through `specone amend` after the owner approves CI-SPEED. AC text unchanged.
- 2026-12-23: CI-DOCS-FAST-AC01 and AC02 amended by CI-SPEED-AC01/AC05: `os-tests` runs on Linux, steps skipped, for every pull request, not only docs-only ones, and on `matrix.os` in the merge queue; the matrix gains 2 Windows shards.
- 2026-12-23: CI-DOCS-FAST-AC01, CI-DOCS-FAST-AC02 amended: CI-SPEED-AC01/AC05: os-tests runs on Linux, steps skipped, for every pull request and on matrix.os in the merge queue
- 2026-12-23: Purpose, scenarios, Requirements and Constraints updated to the amended ACs (v0.32 final audit): no `changes` job or `scripts/ci_changes.py`; every pull request runs the OS entries on Linux with steps skipped. AC text unchanged.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-ci-docs-fast.md.
