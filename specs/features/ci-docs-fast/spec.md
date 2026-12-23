---
id: CI-DOCS-FAST
title: A docs-only pull request runs the macOS check on Linux
status: draft
owner: akmamun
app: cli
code: []
tests: []
depends_on: [CI-QUEUE-MACOS, CI-HYGIENE, CI-DEDUP, CI-FAST, CI-CACHE]
last_reviewed: 2026-12-22
---

# A docs-only pull request runs the macOS check on Linux

## Purpose

Branch protection requires the `os-tests (macos-latest)` check in `.github/workflows/ci.yml`. On a docs-only pull request (`scripts/ci_changes.py` gives `code=false`) every step after checkout is skipped, yet the job still waits for a free macOS runner. On PR #150 (docs only) it waited 15 minutes for a macOS runner with every test step skipped. In the merge queue the macOS entry already runs on `ubuntu-latest` (CI-QUEUE-MACOS-AC01). This spec does the same for a docs-only pull request, so the check reports in seconds; a pull request that changes code still runs on macOS, and any doubt still means code.

## Users and scenarios

- A maintainer opens a docs-only pull request: all required checks report without a macOS runner.
- A maintainer opens a code pull request, or the `changes` job fails: the macOS entry runs on macOS, as today.

## Requirements

- When a pull request's `changes` output `code` is `false` (the same comparison as the step conditions), the system shall run the `os-tests (macos-latest)` entry on `ubuntu-latest`.
- When `code` is anything else (`true`, empty, or missing because `changes` failed or was cancelled), the system shall run that entry on `macos-latest` for a pull request.
- When the workflow runs in the merge queue, the system shall keep running that entry on `ubuntu-latest`.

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
- The fail-closed rule stays (CI-HYGIENE-AC03, CLI-HARDENING-AC09): `scripts/ci_changes.py` is unchanged and writes only `true` or `false`. GitHub compares strings case-insensitively, which is safe because the runner rule and the step conditions use the same comparison.
- A pull request that changes any non-docs path (docs plus code, an empty diff, or a rename from docs to code, where both paths count) gets `code=true` (CI-HYGIENE-AC01) and keeps macOS.
- `ci.yml` runs only on `pull_request` and `merge_group`. Adding `push` or `workflow_dispatch` would give `code=true` and so macOS. The triggers stay guarded by the CI-FAST-AC03 and CI-CACHE-AC01 tests (`on:` is only `pull_request` and `merge_group`).
- The Windows entry stays on `windows-latest` (owner decision): Windows runners did not queue on PR #150, and plan item C3 covers only macOS.
- The `check`, `mass` and `changes` jobs, the `review-smoke` workflow, branch protection and the merge-queue ruleset are out of scope.
- Residual risk, accepted: none new; a docs-only pull request runs no tests on any runner today.
- Expected result, measured after merge (not by a test): on the next docs-only pull request every required check reports and `os-tests (macos-latest)` finishes in under 2 minutes.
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
