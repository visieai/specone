---
id: CI-HYGIENE
title: CI hygiene: docs-only PRs, evals lint, one version everywhere
status: active
owner: akmamun
app: cli
code: [.github/workflows/ci.yml, Makefile, evals/ab/apps/library-django-py/catalog/forms.py, evals/ab/apps/library-django-py/manage.py, evals/ab/apps/library-django-py/minidjango/conf.py, evals/ab/apps/library-django-py/minidjango/db.py, evals/ab/apps/library-django-py/minidjango/http.py, evals/ab/apps/notes-api-py/notes_api/__main__.py, evals/ab/apps/notes-api-py/notes_api/errors.py, evals/ab/apps/notes-api-py/notes_api/server.py, evals/ab/apps/notes-api-py/notes_api/store.py, evals/ab/apps/notes-api-py/notes_api/validation.py, evals/ab/apps/notes-api-py/notes_api/web.py, evals/ab/apps/shop-api-fastapi-py/shop/__main__.py, evals/ab/apps/shop-api-fastapi-py/shop/framework.py, evals/ab/apps/shop-api-fastapi-py/shop/routers/cart.py, evals/ab/apps/shop-api-fastapi-py/shop/routers/orders.py, evals/ab/apps/shop-api-fastapi-py/shop/routers/products.py, evals/ab/runner.py, evals/ab/tasks/library-django-py/02-export-members-csv/reference/catalog/views.py, evals/ab/tasks/library-django-py/03-export-loans-csv/reference/catalog/views.py, evals/ab/tasks/library-django-py/03-export-loans-csv/setup/catalog/views.py, evals/ab/tasks/notes-api-py/02-search-notes/reference/notes_api/validation.py, evals/ab/tasks/notes-api-py/03-edit-note/reference/notes_api/models.py, evals/ab/tasks/notes-api-py/03-edit-note/reference/notes_api/server.py, evals/ab/tasks/notes-api-py/03-edit-note/reference/notes_api/store.py, evals/ab/tasks/notes-api-py/03-edit-note/reference/notes_api/validation.py, evals/ab/tasks/notes-api-py/04-tag-counts/reference/notes_api/server.py, evals/ab/tasks/notes-api-py/05-paginate-notes/reference/notes_api/handlers.py, evals/ab/tasks/notes-api-py/05-paginate-notes/reference/notes_api/validation.py, evals/ab/tasks/shop-api-fastapi-py/01-discount-codes/reference/shop/db.py, evals/ab/tasks/shop-api-fastapi-py/01-discount-codes/reference/shop/routers/discounts.py, evals/ab/tasks/shop-api-fastapi-py/01-discount-codes/reference/shop/routers/orders.py, evals/ab/tasks/shop-api-fastapi-py/03-order-access/reference/shop/routers/orders.py, evals/ab/tasks/shop-api-fastapi-py/04-find-products/reference/shop/routers/products.py, evals/ab/verify.py, evals/agent/runner.py, review/examples/specone-review-publish.yml, review/examples/specone-review.yml, scripts/ci_changes.py, specs/features/cli-windows/spec.md, specs/features/fork-security/design.md]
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

### CI-HYGIENE-AC01: No docs-only check is left

- **Given** the repository
- **When** its scripts and tests are read
- **Then** `scripts/ci_changes.py` does not exist and no test loads it:
  every pull request skips the OS steps (CI-SPEED-AC01), so no change is
  sorted into docs and code

### CI-HYGIENE-AC02: The OS jobs still report

- **Given** `.github/workflows/ci.yml`
- **When** its jobs are read
- **Then** there is no `changes` job, and `os-tests` has no `needs`, no
  job-level `if:` and no `name:` key, so its check names still report
- **And** every `os-tests` step after checkout has
  `if: github.event_name != 'pull_request'` (CI-SPEED-AC01)
- **And** `check` has no `needs`, no job-level `if:` and no step that reads
  the event

### CI-HYGIENE-AC03: Everything runs outside a pull request

- **Given** any event other than `pull_request` (such as `merge_group`)
- **When** CI runs
- **Then** every step of `os-tests` and `mass` runs (CI-SPEED-AC01)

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
- `make format` also runs `ruff check --fix --select E,F` on `evals/`, as it
  already does for the CLI, the review Action and `scripts/` (owner,
  2026-12-12).
- When `GITHUB_OUTPUT` is not set (a local run), `scripts/ci_changes.py`
  prints `code=...` to stdout; CI always sets it (owner, 2026-12-12).
- Changes CLI-WINDOWS-AC03 in effect: on a docs-only pull request
  (CI-HYGIENE-AC01) the macOS and Windows jobs still run and report but skip
  their test steps. As for earlier amendments (PROOF-INPUTS, HARDENING),
  CLI-WINDOWS gets a History line and its AC text stays as approved; the
  owner approved this change with CI-HYGIENE (D0034).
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
- **Release tag (AC05):** a specone release named as a pin or link to use
  now. A history note ("since vX.Y.Z") and the version comment after a
  pinned third-party action's SHA (`# vX.Y.Z`) are not release tags.

## Open questions

## History

- 2026-12-12: Created from the v0.21.0 plan (owner: "all fixes go into 21").
- 2026-12-12: Constraint on CLI-WINDOWS-AC03 reworded to the History-line precedent (task 1.4 review); AC text unchanged.
- 2026-12-12: Glossary entry "Release tag (AC05)" added during the build: history notes ("since vX.Y.Z") and pinned third-party action version comments are not specone release tags; AC text unchanged.
- 2026-12-12: Review fix: `scripts/ci_changes.py` writes one stderr line when git cannot read the changed paths (it still outputs code=true, AC03).
- 2026-12-12: Done (full lane); change note changes/2026-12-12-ci-hygiene.md.
- 2026-12-13: CLI-HARDENING-AC09 makes os-tests fail closed (`!= 'false'`, job `if: ${{ !cancelled() }}`); AC text unchanged.
- 2026-12-18: Changed by CI-FAST (owner-approved with CI-FAST): CI no longer runs on a push to `main` (CI-FAST-AC03), so the push case of AC03 no longer occurs; AC text kept.
- 2026-12-22: Changed by CI-DEDUP (owner-approved with CI-DEDUP): `mass` now needs `changes` and skips its steps on a docs-only pull request with the same fail-closed rule as `os-tests` (CI-DEDUP-AC02); `evals/` counts as code. AC text unchanged.
- 2026-12-23: Amended by CI-SPEED-AC01: CI-HYGIENE-AC01, CI-HYGIENE-AC02, CI-HYGIENE-AC03: the `changes` job and `scripts/ci_changes.py` are removed; `os-tests` steps skip on every pull request and run on any other event. Applies only through `specone amend` after the owner approves CI-SPEED. AC text unchanged.
- 2026-12-23: CI-HYGIENE-AC01, AC02 and AC03 amended by CI-SPEED-AC01: the `changes` job and `scripts/ci_changes.py` are removed; the `os-tests` and `mass` steps after checkout skip on every pull request and run on any other event.
- 2026-12-23: CI-HYGIENE-AC01, CI-HYGIENE-AC02, CI-HYGIENE-AC03 amended: CI-SPEED-AC01: the changes job and scripts/ci_changes.py are removed; the os-tests and mass steps skip on every pull request and run on any other event
