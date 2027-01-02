---
id: CI-QUEUE-LINUX
title: The merge queue runs the macOS check on Linux; real macOS runs on main
status: active
owner: akmamun
app: cli
code: [.github/workflows/ci.yml, CONTRIBUTING.md, specs/features/ci-cache/spec.md, specs/features/ci-fast/spec.md]
tests: [plugin/cli/tests/]
test: make -C ../.. test-spec SPEC=CI-QUEUE-LINUX
depends_on: [CI-SPEED, CI-QUEUE-MACOS, CI-DOCS-FAST, GUARD-WINDOWS]
last_reviewed: 2026-12-25
---

# The merge queue runs the macOS check on Linux; real macOS runs on main

## Purpose

Branch protection on `main` requires the check `os-tests (macos-latest)`. CI-QUEUE-MACOS made the merge queue report it from a Linux runner, because a queued macOS job waited for a GitHub macOS runner and was cancelled. CI-SPEED moved the macOS job back onto `macos-latest` in the merge queue, and the same failure came back: on 2026-12-24 the macOS job was cancelled after exactly 15 minutes, with no runner and 0 steps, in the merge-queue runs 51575885442, 51629023680 and 51631855734 and in the manual run 51623176181. Each cancel dropped the pull request from the queue; to merge v0.32.0 the owner had to take the macOS check out of the required checks for one merge. The job's own `timeout-minutes` is 30 and the queue's response timeout is 60 minutes, so the 15-minute cancel comes from GitHub, not from our settings. This change restores CI-QUEUE-MACOS's fix: in the merge queue the macOS entry runs on `ubuntu-latest` with its steps skipped, so the required check reports in seconds and never waits for a macOS runner. Real macOS tests run after the merge, on every push to `main`, and on the manual `ci` run (GUARD-WINDOWS-AC03). The required checks do not change. Expected outcome: no merge-queue run is cancelled or dropped because no macOS runner was free.

## Expected outcome

| Measure | Before (2026-12-24) | After |
|---|---|---|
| Merge-queue or manual runs whose `os-tests (macos-latest)` was cancelled with no runner | 4 (runs above) | 0 in the merge queue |
| Time for `os-tests (macos-latest)` to report in the merge queue | up to 15 min, then cancelled | under 1 minute |
| Pushes to `main` with a real macOS test result | 0 (no push trigger) | every push, after any re-run |
| Required checks in the branch protection of `main` | 6 names | the same 6 names |

How measured: the workflow tests for AC01 to AC03; after merge, `gh run list --workflow ci.yml --event merge_group --limit 20 --json databaseId,conclusion` and `gh run view <id> --json jobs` for the macOS job's runner and time; `gh run list --workflow ci.yml --event push --branch main` for the macOS results on `main`.

## Users and scenarios

- A maintainer enqueues a green pull request: the queue reports `os-tests (macos-latest)` from a Linux runner in seconds, runs the Windows shards, `check` and `mass` in full, and merges without waiting for a macOS runner.
- The pull request merges: the push to `main` runs CI on every runner OS, macOS included. A macOS-only failure shows there and is fixed with a follow-up pull request.
- Before queueing a release pull request, the maintainer runs `gh workflow run ci --ref <branch>`: macOS and Windows run for real on the branch (GUARD-WINDOWS-AC03, unchanged).

## Requirements

- When CI runs for a `merge_group` event, the system shall run the `os-tests (macos-latest)` entry on `ubuntu-latest` with every step after checkout skipped.
- When a commit is pushed to `main`, the system shall run the `ci` workflow, with the macOS entry on `macos-latest` and every step run.
- When CI runs for a `workflow_dispatch` event or any event other than `pull_request` and `merge_group`, the system shall run every `os-tests` entry and step on its own runner OS (fail closed).
- While a run is a `merge_group` run, the system shall run both Windows entries on `windows-latest` with every step, as before.

## Acceptance criteria

### CI-QUEUE-LINUX-AC01: CI runs on a push to main

- **Given** `.github/workflows/ci.yml`
- **When** its `on:` triggers are read
- **Then** they are exactly `pull_request` to `main`, `merge_group`, `push` to `main` and `workflow_dispatch`; the `push` trigger has `branches: [main]` and no `tags`, `paths` or `paths-ignore`, so a `v*` tag does not start it
- **And** the workflow-level `concurrency` is unchanged, so a push run has its own group (`github.run_id`) and is never cancelled (CI-SPEED-AC04)

### CI-QUEUE-LINUX-AC02: The macOS entry runs on Linux in the merge queue only

- **Given** the `os-tests` job of `.github/workflows/ci.yml`
- **When** its `runs-on` and the `if:` of every step after checkout are evaluated for the macOS entry, for the Windows entries, and for each event
- **Then** the macOS entry gets `ubuntu-latest` on `merge_group`, with every step after checkout skipped
- **And** the macOS entry gets `macos-latest` on `push`, on `workflow_dispatch` and on any other event except `pull_request` (such as `schedule`), with every step run (fail closed)
- **And** both Windows entries get `windows-latest` on `merge_group`, `push` and `workflow_dispatch`, with every step run
- **And** for every entry and event, the steps after checkout run exactly when the evaluated runner equals `matrix.os`; all those steps carry the same `if:` expression
- **And** the matrix still has only the `include` entries `{os: macos-latest}`, `{os: windows-latest, shard: 1}` and `{os: windows-latest, shard: 2}`, with no `exclude`, no `name:` key, no `needs`, no job-level `if:` and `timeout-minutes: 30`, so the required check names report on every event (CI-SPEED-AC02)

### CI-QUEUE-LINUX-AC03: The docs say where macOS runs

- **Given** the `os-tests` and `mass` job comments and the `workflow_dispatch` comment in `ci.yml`, and the "Where CI runs each check" item of `CONTRIBUTING.md`
- **When** they are read
- **Then** the `os-tests` comment and the CONTRIBUTING item each say the merge queue reports `os-tests (macos-latest)` from a Linux runner with its steps skipped, so it never waits for a macOS runner, and that real macOS tests run on every push to `main` and on the manual run; each names CI-QUEUE-LINUX
- **And** each says the residual risk: a macOS-only failure is first seen on `main` after the merge
- **And** no comment says the merge queue runs macOS, and the manual-run comment no longer says "as in the merge queue"
- **And** CONTRIBUTING's release steps say to wait, before tagging a release, until the push run on `main` passes `os-tests (macos-latest)`
- **And** `CONTRIBUTING.md` still lists the same 6 required checks

## Constraints and non-goals

- Amends approved ACs, each through `specone amend <ID>` (D0034, AMEND-PROOF), run once per spec in the CI-WINDOWS-PR build with the combined wording (`--source CI-WINDOWS-PR`; CI-FAST and CI-CACHE with `--source CI-QUEUE-LINUX`): CI-SPEED-AC01 (the triggers add `push`; the macOS entry runs on Linux in the merge queue; the `os-tests` step condition is no longer exactly `github.event_name != 'pull_request'`), CI-SPEED-AC02 (its And: the macOS entry runs on `ubuntu-latest`, not `macos-latest`, in a `merge_group` run), CI-SPEED-AC05 (the merge queue no longer runs macOS), CI-FAST-AC03 (a `push` trigger to `main` is added back, for the macOS tests), CI-QUEUE-MACOS-AC01 (the `runs-on` rule and the comment), CI-DOCS-FAST-AC01 (the exact `runs-on` text and its per-event table), CI-DOCS-FAST-AC02 (the comment no longer says the queue may wait for a macOS runner), CI-HYGIENE-AC02 (its And on the exact step condition), CI-HYGIENE-AC03 (the macOS entry skips its steps in the merge queue), CLI-HARDENING-AC09 (the exact step condition), CI-FETCH-TAGS-AC01 (its third And names the exact condition; the fetch step takes the job's shared condition), CLI-WINDOWS-AC03 (the merge queue runs no `macos-latest` job; a push to `main` does), UPGRADE-TEST-AC04 (its When: `os-tests` runs the upgrade tests on macOS after the merge, not in the queue), GUARD-WINDOWS-AC03 (its Then: the manual run still runs every step on its own runner OS, but no longer "as in the merge queue", which skips macOS), CI-CACHE-AC01 (`ci.yml`'s triggers add `push` to `main`; the 2026-12-19 owner-decision constraint that `ci.yml` keeps only `pull_request` and `merge_group` no longer holds).
- The CI-CACHE-AC02 test helper (`test_ci_cache.py` `EVENT_RUNNER`) is updated to read the new `runs-on` expression; it still counts only `matrix.os` as the cached runner. CI-CACHE-AC02's text is unchanged, with a History line; so is CI-FAST-AC01's.
- Combines with CI-WINDOWS-PR (same batch, built after this spec): the final `runs-on` gives the macOS entry `ubuntu-latest` on `pull_request` and `merge_group`, and gives each Windows entry `windows-latest` on every event. This spec's tests do not pin the `pull_request` behavior of the Windows entries, so CI-WINDOWS-PR changes it without breaking them.
- If the macOS job on a push to `main` is cancelled with no runner, the maintainer re-runs it (`gh run rerun <id> --failed`); a cancelled push run blocks nothing.
- Default (open question below): before tagging a release, the maintainer waits for the push run on `main` to pass `os-tests (macos-latest)`, because `release.yml` runs only on `ubuntu-latest`.
- No change to the required checks, the merge-queue ruleset, `check`, `mass`, `review-smoke`, `release.yml`, `cache-warm.yml` or the test commands (CI-SPEED-AC03).
- Default (open question below): a push to `main` runs the whole `ci` workflow, as a manual run does; one rule for every event other than `pull_request` and `merge_group` keeps the workflow simple. The extra Linux and Windows minutes run after the merge and block nobody.
- Residual risk, accepted in the plan: a macOS-only bug is first seen on `main` after the merge; the Windows shards still test path handling before the merge. A red run on `main` blocks no merge; the maintainer fixes it with a follow-up pull request.
- Why Linux with skipped steps and not a skipped job: a job-level `if:` does not expand the matrix, so `os-tests (macos-latest)` would never report and the queue would wait (CI-SPEED, CI-DOCS-FAST pattern).
- Similar projects: GitHub's merge-queue docs say the queue waits for every required check to report; projects with scarce runners run them after the merge on `push` to the default branch.
- No new dependency. Tests: 1-2 per Then/And clause, with the expression evaluator of `test_ci_docs_fast.py`; no layout checks.

## Glossary

- **Merge queue**: GitHub's queue that tests a pull request on the latest `main` (event `merge_group`) before it merges.
- **Required check**: a check name that branch protection must see pass before a merge.
- **Manual run**: a run of `ci` started with `gh workflow run ci --ref <branch>` (GUARD-WINDOWS-AC03).

## Open questions

- [x] Before tagging a release, does the maintainer wait for the push run on `main` to pass `os-tests (macos-latest)`? Recommended: yes (one line in CONTRIBUTING's release steps; `release.yml` tests only on Linux, so this is the only macOS gate a release has). **Answer (owner, 2026-12-25):** yes; CONTRIBUTING's release steps say to wait for the push run on `main` to pass `os-tests (macos-latest)` before tagging.
- [x] Now that `ci.yml` runs on every push to `main` and saves the pip cache there, is `cache-warm.yml` still needed? Recommended: keep it unchanged in this spec (CI-CACHE stays as approved, no extra scope); drop it later in its own maintenance spec once a push run's cache save is seen working. **Answer (owner, 2026-12-25):** keep `cache-warm.yml` unchanged in this spec.
- [x] Does a push to `main` run the whole `ci` workflow, or only the macOS entry's steps? Recommended: the whole workflow (no extra condition; same as a manual run; the minutes are free on a public repository and block no merge). **Answer (owner, 2026-12-25):** the whole `ci` workflow runs on a push to `main`.
## History

- 2026-12-24: Created (v0.33 plan P3, docs/proposals/2026-12-24-v033-plan.md).
- 2026-12-24: Spec review applied: CI-CACHE-AC01 and GUARD-WINDOWS-AC03 listed as amended; CI-CACHE-AC02 test helper update named; AC03 covers the `mass` and manual-run comments and the release wait; combined build order with CI-WINDOWS-PR; cancelled push run re-run; open questions on the release wait and `cache-warm.yml`.
- 2026-12-25: Owner answered the open questions: wait for macOS on the push run before tagging; keep cache-warm.yml; a push runs the whole workflow.
- 2026-12-25: Correction: 5 merge-queue runs had `os-tests (macos-latest)` cancelled with no runner on 2026-12-24, not 3: also 51635702723 and 51635634287. `review-smoke (macos-latest)` was cancelled the same way on pull request runs 51627587498 and 51637338050; this spec does not change `review-smoke` (owner follow-up; the owner set `SPECONE_REVIEW_SMOKE=false` on 2026-12-25).
- 2026-12-25: Done (full lane); change note changes/2026-12-25-ci-queue-linux.md.
- 2026-12-25: The amends named in the Constraints ran once per spec in the CI-WINDOWS-PR build with the combined wording (`--source CI-WINDOWS-PR`; CI-FAST and CI-CACHE with `--source CI-QUEUE-LINUX`), not right after this spec (batch audit: fewer owner re-approvals). no AC changed.
- 2027-01-01: Constraints corrected (review F3): how and when the amends ran, and the CI-FAST-AC01 History line. No AC changed.
