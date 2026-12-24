---
id: CI-FETCH-TAGS
title: CI fetches only the previous release tag for the upgrade tests
status: active
owner: akmamun
app: cli
code: [scripts/fetch_release_tag.py, .github/workflows/ci.yml]
tests: []
depends_on: [UPGRADE-TEST, CI-HYGIENE, CI-DOCS-FAST, CI-FAST]
last_reviewed: 2026-12-24
---

# CI fetches only the previous release tag for the upgrade tests

## Purpose

The upgrade tests (UPGRADE-TEST) build a project with the previous release's CLI and upgrade it with the CLI under test. To find that release, they run `git tag --merged HEAD`, which needs the full history. So the `check` and `os-tests` jobs clone with `fetch-depth: 0`, which fetches every commit and tag. The tests only need one tag and its files. This spec makes those jobs clone one commit, as `actions/checkout` does by default. A small script then fetches only the previous release tag. The tests pick that tag by version number, not by history.

## Users and scenarios

- A contributor opens a pull request: `check` and `os-tests` clone one commit, fetch one tag and run the upgrade tests as before.
- A pull request enters the merge queue: the same steps run on the queue's merge commit.
- A contributor runs `make test` in a full local clone: the upgrade tests pick the same tag as before.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| Git data fetched per `check` and `os-tests` job (a local `file://` clone of the repository, `du -sk .git`) | 8.3 MB (full history, 34 tags) | 4.3 MB or less (one commit and one tag) |
| Commits and tags those jobs fetch | all of them | `HEAD` and one release tag, each at depth 1 |
| Checkout plus tag fetch time (`gh run view --json jobs`, step times) | 1 to 2 s on Linux and macOS, 9 s on Windows (run 51077114236) | not more than before on any OS |
| Upgrade tests that run and pass in those jobs | all | all, unchanged |

The time gain is small because the repository is small; the main gain is that fetch cost no longer grows with history.

## Requirements

- When the `check` or `os-tests` job checks out the code, the system shall fetch one commit and no tags.
- When the tests are about to run in those jobs, the system shall fetch only the previous release tag at depth 1.
- When the upgrade tests look for the previous release, the system shall choose it by version among the local tags, without reading history.
- If no previous release tag exists on `origin`, then the system shall fail the upgrade tests in CI with a message that names the cause.
- If `git` is missing or a remote call fails, then the system shall fail the job with the failed step and its error.

## Acceptance criteria

### CI-FETCH-TAGS-AC01: The two jobs clone one commit and fetch one tag

- **Given** `.github/workflows/ci.yml`
- **When** the workflow tests read the `check` and `os-tests` jobs
- **Then** neither job's checkout sets `fetch-depth` or `fetch-tags`, so it fetches only the triggering commit (the `actions/checkout` default)
- **And** each job has a step that runs `python scripts/fetch_release_tag.py`, after `setup-python` and before the step that runs the tests
- **And** in `os-tests` that step has the same `github.event_name != 'pull_request'` condition as the other steps after checkout, so a pull request skips it (CI-SPEED-AC01)

### CI-FETCH-TAGS-AC02: The script fetches the previous release tag

- **Given** a temp bare repository used as `origin` with the annotated tags `v0.9.0`, `v0.10.0`, `v0.11.0-rc1`, `v0.12.0` and `v1.x`, and a depth-1 clone made with `git clone --depth 1 --no-tags`, whose `HEAD` has `__version__ = "0.11.0"` in `plugin/cli/src/specone/__init__.py`
- **When** `python scripts/fetch_release_tag.py` runs in the clone
- **Then** it exits 0, prints `fetched v0.10.0`, and `v0.10.0` is the only local tag
- **And** `git archive v0.10.0 plugin/cli/src` then succeeds in the clone, so the shallow clone holds the tag's files
- **And** it picks the newest tag of the form `v<major>.<minor>.<patch>` whose version is not above `HEAD`'s `__version__` and whose commit is not `HEAD`; for an annotated tag, the commit is the peeled `^{}` entry
- **And** with `HEAD` itself tagged `v0.10.0`, it fetches `v0.9.0`
- **And** with `HEAD`'s version `0.12.0`, it fetches `v0.12.0`

### CI-FETCH-TAGS-AC03: The script fails closed

- **Given** the clone of AC02
- **When** `origin` has no tag that AC02's rule picks
- **Then** the script prints `no previous v* release tag on origin`, fetches nothing and exits 0, so the upgrade tests fail in CI with their own message (AC04)
- **And** when `git` is not on `PATH`, it prints `git not found` and exits 1
- **And** when `git ls-remote` or `git fetch` still fails after 3 attempts, it exits 1 and prints the step (`ls-remote` or `fetch`), the tag when known, and git's stderr

### CI-FETCH-TAGS-AC04: The upgrade tests choose the tag without history

- **Given** a depth-1 clone that holds only the tag the script fetched
- **When** the UPGRADE-TEST tests look for the previous release
- **Then** they choose it with AC02's rule over the local tags and run as before; they never call `git tag --merged`
- **And** the tests load that rule from `scripts/fetch_release_tag.py`, so the script and the tests cannot pick different tags
- **And** when no local tag fits, they fail in CI with `no previous v* release tag (run python scripts/fetch_release_tag.py)`, and outside CI they skip with the same message (UPGRADE-TEST-AC04, amended)

## Constraints and non-goals

- The script uses only the Python standard library and `git`; no new dependency. It reads remote tags with `git ls-remote --tags origin "v*"` and fetches one with `git fetch --no-tags --depth=1 origin +refs/tags/<tag>:refs/tags/<tag>`; a missing `__version__` line is a plain error exit 1.
- The `changes`, `mass` and `review-smoke` jobs are unchanged (no test asserts it).
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.
- The script retries a failed `ls-remote` or `fetch` up to 3 times in total, as `actions/checkout` retries its own fetch. Each attempt has a 60 s timeout; a timeout counts as a failed attempt.
- The script prints only tag names and git's stderr; it never prints a URL with a token. `persist-credentials: false` stays: `origin` is public, so no login is needed.
- A pull request from a fork checks out the base repository's merge ref, so `origin` is the base repository and holds the release tags.
- A pull request's merge commit and a merge-queue commit are never tagged, so `HEAD` is not a release there. The rule still skips a tag on `HEAD` for local runs.
- The version cap stands in for `--merged HEAD`. In CI, `HEAD` contains the newest tag on `main`, because release tags are made on `main` after the release pull request merges. A tag above `HEAD`'s version, such as one made after an old branch forked, is never picked.
- Tags with a `-` suffix (pre-releases) and tags not in `vX.Y.Z` form are ignored, as UPGRADE-TEST already skips `-` tags.
- A shallow clone is supported: `git archive <tag>` needs only the tag's commit and tree, which a depth-1 fetch brings.
- `fetch-tags: true` with depth 1 was measured and rejected: it fetched 7.8 MB, close to the full clone's 8.3 MB, because it brings every tag's tree.
- Windows `os-tests` runs steps with bash, and the step calls Python directly, so it needs no shell features.
- Local runs never fetch: the tests read only local tags, so a full clone behaves as before.
- Amends UPGRADE-TEST, through `specone amend` and the owner's approval once this spec is approved: UPGRADE-TEST-AC04 (the line "both jobs' checkouts set `fetch-depth: 0`" and the no-tag message), its Constraint on `fetch-depth: 0` ("a tag-only fetch is not enough") and its Glossary entry Previous release ("that `HEAD` contains"). It has a History line now.
- Out of scope: the `changes` job (its diff needs the base commit; CI-HYGIENE), the release workflow and `make skill-releases`, which reads every tag on a maintainer's machine.

## Glossary

- **Previous release**: the newest `vX.Y.Z` tag whose version is not above `HEAD`'s `__version__` and whose commit is not `HEAD`.
- **Depth-1 clone (shallow clone)**: a clone with one commit and no history before it.
- **Peeled entry**: the `refs/tags/<tag>^{}` line of `git ls-remote`, which names the commit an annotated tag points to.
- **Merge queue**: GitHub's queue that tests a pull request on the latest `main` before it merges (`merge_group` event).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-23: Created (v0.32, proposal S7; owner decision 2026-12-23).
- 2026-12-23: Spec review applied: `--no-tags` test clone, 60 s timeout per attempt, one shared rule for the script and the tests, version file named, fork pull requests.
- 2026-12-23: Redundancy pass: AC01 unchanged-jobs And-line, AC02 git-command And-line (now a Constraint), AC03 `__version__` case and AC04 full-clone example (same rule as AC02, loaded from the script) cut.
- 2026-12-23: Amended by CI-SPEED-AC01: CI-FETCH-TAGS-AC01: the `os-tests` fetch step's condition is `github.event_name != 'pull_request'`. Applies only through `specone amend` after the owner approves CI-SPEED. AC text unchanged.
- 2026-12-23: CI-FETCH-TAGS-AC01 amended by CI-SPEED-AC01: the `os-tests` fetch step's condition is `github.event_name != 'pull_request'`.
- 2026-12-23: CI-FETCH-TAGS-AC01 amended: CI-SPEED-AC01: the os-tests fetch step's condition is github.event_name != 'pull_request'
- 2026-12-24: Done (full lane); change note changes/2026-12-24-ci-fetch-tags.md.
