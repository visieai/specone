---
id: CI-QUEUE-MACOS
title: The merge queue does not wait on macOS runners
status: active
owner: akmamun
app: cli
code: [.github/workflows/ci.yml, specs/features/ci-cache/spec.md, specs/features/ci-fast/spec.md]
tests: [plugin/cli/tests/test_ci_queue_macos.py]
depends_on: []
last_reviewed: 2026-12-24
---

# The merge queue does not wait on macOS runners

## Purpose

The merge queue re-runs CI before it merges a pull request. Twice during the v0.30.0 release its macOS test job waited 15 minutes for a GitHub macOS runner, was cancelled without running a test, and dropped the pull request from the queue. Branch protection requires the `os-tests (macos-latest)` check, so the job cannot simply be left out. In the merge queue it runs on a Linux runner instead; pull requests still run it on macOS.

## Users and scenarios

- A maintainer enqueues a pull request whose checks passed; the queue reports every required check without waiting for a macOS runner.
- A contributor opens a pull request; the macOS and Windows tests still run on real macOS and Windows runners.

## Requirements

- When CI runs for a `merge_group` event, the system shall run the `os-tests (macos-latest)` job on a Linux runner.
- When CI runs for a `pull_request` event, the system shall run `os-tests` on macOS and Windows as before.

## Acceptance criteria

### CI-QUEUE-MACOS-AC01: The merge queue runs macOS on macOS, a pull request on Linux

- **Given** `.github/workflows/ci.yml`
- **When** its `os-tests` job is read
- **Then** its matrix has the `include` entries `{os: macos-latest}`, `{os: windows-latest, shard: 1}` and `{os: windows-latest, shard: 2}` with no `exclude`, and its `runs-on` is `ubuntu-latest` when `github.event_name` is `pull_request`, else `matrix.os`; so a merge-queue run tests on macOS and Windows, and a pull request run reports `os-tests (macos-latest)` from a Linux runner with its steps skipped; a comment in the job says the merge queue may wait for a free macOS runner and that a pull request gets no macOS result before it is queued (CI-SPEED-AC01, CI-SPEED-AC02)

## Constraints and non-goals

- No change to branch protection, the merge-queue ruleset, the other jobs, the Windows job or the step conditions (CI-HYGIENE-AC02).
- The `review-smoke` macOS job is out of scope (it does not run in the merge queue).
- Residual risk, accepted: the merge-queue commit (the pull request on top of the latest `main` and any pull requests queued ahead) is not tested on macOS; each pull request run tested its own changes on macOS.

## Glossary

## Open questions

## History

- 2026-12-21: Created.
- 2026-12-21: Review F2: branch protection requires `os-tests (macos-latest)`, so AC01 changed from excluding the macOS job in the merge queue to running it on a Linux runner there (owner's choice).
- 2026-12-22: Done (full lane); change note changes/2026-12-22-ci-queue-macos.md.
- 2026-12-22: Changed by CI-DOCS-FAST (owner-approved, docs/proposals/2026-12-22-v032-plan.md C3): CI-QUEUE-MACOS-AC01: a docs-only pull request also runs the macOS entry on ubuntu-latest; test_ci_queue_macos.py now expects the CI-DOCS-FAST expression.
- 2026-12-23: Amended by CI-SPEED-AC01/AC02: CI-QUEUE-MACOS-AC01: the macOS entry runs on `macos-latest` in the merge queue and on `ubuntu-latest`, steps skipped, on every pull request. Applies only through `specone amend` after the owner approves CI-SPEED. AC text unchanged.
- 2026-12-23: CI-QUEUE-MACOS-AC01 amended by CI-SPEED-AC01/AC02: the macOS entry runs on `macos-latest` in the merge queue and on `ubuntu-latest`, steps skipped, on every pull request; the matrix gains 2 Windows shards.
- 2026-12-23: CI-QUEUE-MACOS-AC01 amended: CI-SPEED-AC01/AC02: macOS runs on macOS in the merge queue and on Linux, steps skipped, on every pull request; 2 Windows shards
- 2026-12-24: Done (full lane); change note changes/2026-12-24-ci-queue-macos.md.
