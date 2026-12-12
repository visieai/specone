---
id: CI-HYGIENE
title: CI hygiene: docs-only PRs, evals lint, one version everywhere
status: draft
owner: akmamun
app: cli
code: []
tests: []
depends_on: [CLI-WINDOWS, TEST-HYGIENE, FORK-SECURITY, MAKE-RELEASE]
last_reviewed: 2026-12-12
---

# CI hygiene: docs-only PRs, evals lint, one version everywhere

## Purpose

CI runs the macOS and Windows test jobs (about 14 minutes) on every pull
request, also when it changes only docs. The `evals/` code is never linted.
Some version numbers and install pins are tested to match, others are not,
so a release can ship with a stale pin. This spec skips the slow OS test
steps on docs-only pull requests. The required checks still report. It also
lints `evals/` and adds one test that every version and pin agree.

## Users and scenarios

- A maintainer opens a docs-only pull request; its checks finish without the
  OS test steps. The merge queue still runs them in full (AC03).
- A release is prepared; a test fails if any version or pin was missed.

## Requirements

- When a pull request changes only docs, the system shall skip the OS test
  steps but still report the required `os-tests` checks.
- When the merge queue or a push runs CI, or the changed paths cannot be
  read, the system shall run every step.
- When `make lint` runs, the system shall check `evals/` for errors and
  formatting.
- When the tests run, the system shall fail if any version or release tag
  in the release files differs from the CLI version.

## Acceptance criteria

### CI-HYGIENE-AC01: Docs-only changes are recognised

- **Given** a list of changed paths
- **When** `scripts/ci_changes.py` sorts them
- **Then** it reports `code=false` only when the list is not empty and every
  path either starts with `docs/`, or ends with `.md` (lower case) and does
  not start with `plugin/` or `review/src/`
- **And** any other path, or an empty list, gives `code=true`
- **And** for a renamed file both the old and the new path are in the list,
  and a deleted file is in the list

### CI-HYGIENE-AC02: The OS jobs still report

- **Given** `.github/workflows/ci.yml`
- **When** its jobs are read
- **Then** a `changes` job (on ubuntu, with `timeout-minutes`) outputs
  `code`, and `os-tests` has `needs: changes` and no job-level `if:`
- **And** every `os-tests` step after checkout has
  `if: needs.changes.outputs.code == 'true'`
- **And** the `os-tests` matrix is still `[macos-latest, windows-latest]` and
  its job name is unchanged; `check` and `mass` have no `needs: changes` and
  no step that reads `needs.changes`

### CI-HYGIENE-AC03: Everything runs outside a readable pull request

- **Given** any event other than `pull_request` (such as `merge_group` or
  `push`), or a `pull_request` whose changed paths cannot be read
- **When** the `changes` job runs
- **Then** it outputs `code=true`

### CI-HYGIENE-AC04: evals is linted

- **Given** the Makefile
- **When** `make lint` runs
- **Then** ruff checks `evals/` with rule sets `E` and `F` and checks its
  formatting, with the line length and format settings of
  `plugin/cli/pyproject.toml`; the fixture projects under `evals/seeds/` and
  `evals/mass/fixtures/` are left out; both exit 0
- **And** `make format` formats `evals/` with the same settings and
  exclusions

### CI-HYGIENE-AC05: One version everywhere

- **Given** the repository
- **When** the version test runs
- **Then** each file in `VERSION_PLACES` of `scripts/release.py` exists and
  its version equals the CLI version
- **And** in every file of `DOC_FILES`, every release tag `vX.Y.Z` (with or
  without a leading `@` or `#`) equals `v<CLI version>`
- **And** the test takes both lists from `scripts/release.py`, not from a
  copy

### CI-HYGIENE-AC06: The example workflow has no stale TODO

- **Given** the files in `review/examples/`
- **When** the test reads them
- **Then** none contains `TODO(owner)`, and each `RELEASE_SHA` line follows a
  comment that says to replace `RELEASE_SHA` with the release tag or its full
  commit SHA

## Constraints and non-goals

- No new GitHub Action or dependency; standard library only for the script.
- The changed paths come from `git diff --name-status <base>...<head>` with
  enough fetch depth for the merge base; when that fails, the script outputs
  `code=true` (AC03), so an error never skips tests.
- The `RELEASE_SHA` placeholder itself stays: the FORK-SECURITY-AC07 tests
  expect `visieai/specone/review@RELEASE_SHA`. The `TODO(owner)` note in the
  FORK-SECURITY design is replaced by this spec.
- The full CLI rule set (docstrings, types) is not applied to `evals/`; mypy
  does not cover `evals/`.
- No change to the CI triggers or to the required check names.
- Changes CLI-WINDOWS-AC03. Its Given becomes "a pull request to `main` that
  changes more than docs (CI-HYGIENE-AC01), or a push to `main`", and its
  matching Requirement line changes the same way. Needs the owner's
  re-approval (D0034); both specs get a History line.
- Not covered (owner repo settings): the review smoke job
  (`SPECONE_REVIEW_SMOKE`). CI on other branches is not needed:
  `pull_request` and `merge_group` check everything that lands on `main`.

## Glossary

- **Required check:** a CI job name that branch protection must see pass
  before a pull request can merge.
- **Docs-only change:** a pull request where every changed path passes the
  AC01 rule.
- **Merge queue:** GitHub's queue that tests a pull request once more, as a
  `merge_group` event, before it lands on `main`.
- **Install pin:** a release tag such as `@v0.20.0` in an install command or
  example.
- **CLI version:** `__version__` in `plugin/cli/src/specone/__init__.py`.

## Open questions

## History

- 2026-12-12: Created from the v0.21.0 plan (owner: "all fixes go into 21").
