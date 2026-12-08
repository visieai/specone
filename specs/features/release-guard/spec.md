---
id: RELEASE-GUARD
title: Release only from main, after the full checks
status: active
owner: akmamun
app: cli
code: [.github/workflows/release.yml, scripts/dist.py, CONTRIBUTING.md]
test: make -C ../.. test
tests: [plugin/cli/tests/test_dist.py]
depends_on: []
last_reviewed: 2026-12-08
---

# Release only from main, after the full checks

## Purpose

Pushing a `v*` tag starts the release workflow. It builds the `dist`
branch and publishes a GitHub Release. Today it runs for a tag on any
commit, even one that was never merged into `main`, so a tag pushed by
mistake on an unmerged branch publishes unreviewed code. It also skips
`make mass`, which CI runs on every pull request (it already runs `make
check`). This spec makes the workflow refuse a tag that is not on `main`
and run `make mass` before anything is built or published.

## Users and scenarios

- The maintainer tags the merge commit on `main`: the release runs as
  before, with `make mass` added before publishing.
- The maintainer tags a commit that is not on `main` by mistake: the
  release stops at its first check, and nothing is built, pushed or
  published.

## Requirements

- When asked to check a tag whose commit is not on `main`, the release
  script shall fail and name the tag and `main`.
- When the release workflow runs, the system shall check the tag against
  `main` before any other step, and run `make mass` before building or
  publishing anything.

## Acceptance criteria

### RELEASE-GUARD-AC01: The release script refuses a tag not on main

- **Given** a repository with `origin/main` and a `v*` tag
- **When** `python scripts/dist.py check-main --tag <tag>` runs
- **Then** it exits 0 when `origin/main` contains the tag's commit (the
  tip or an older commit), and otherwise exits non-zero with an error that
  names the tag and `main`, also when `origin/main` or the tag cannot be
  resolved to a commit

### RELEASE-GUARD-AC02: The workflow checks main first and runs make mass before publishing

- **Given** the release workflow `.github/workflows/release.yml`
- **When** its steps are read in order
- **Then** the `check-main` step comes right after checkout and the Python
  setup, before the version check and every build, push and release step,
  and a
  `make mass` step comes after `make check` and before `make dist`, the
  push of `dist` and the GitHub Release

### RELEASE-GUARD-AC03: The release rules say to tag main

- **Given** the release rules in `CONTRIBUTING.md`
- **When** a maintainer looks up how to cut a release
- **Then** the rules say to tag the merge commit on `main` after the pull
  request is merged, that the release workflow refuses a tag not on
  `main`, and that the owner can add a tag rule for `v*` tags and branch
  protection for `dist` in the repository settings

## Constraints and non-goals

- "On `main`" means `origin/main` contains the commit (an ancestor or the
  tip), so an older `main` commit can still be tagged. `origin/main` is
  the `main` branch fetched by the workflow's checkout, which keeps
  `fetch-depth: 0`.
- An annotated tag is resolved to its commit. The check fails closed: a
  missing `origin/main`, a tag that is not a commit or a git error is a
  refusal, never a pass.
- The check is deterministic code in `scripts/dist.py`, tested by unit
  tests; the workflow only calls it. Step order is proven by a test that
  reads `release.yml`, as the existing release tests do.
- `make mass` runs as `make mass PY=python`, as in CI. The speed benchmark
  (`make bench`) stays out of the release: it only warns.
- Whether CI passed on the tagged commit is not checked; the release runs
  `make check` and `make mass` itself.
- The workflow does not delete or move a refused tag; the maintainer
  deletes it and tags the right commit.
- Repository settings (tag rules, branch protection) are the owner's and
  are only documented here; no API call changes them.
- No new dependency.

## Glossary

- **`dist` branch**: the slim release-only branch the release workflow
  builds and pushes (D0029).
- **`make mass`**: the fixture matrix, spec fuzz and eval-tool tests; CI
  runs it on every pull request.

## Open questions

## History

- 2026-12-08: Created (owner: "do item 1 first"; project review item C4:
  a release can run from any tag).
- 2026-12-08: Changed: the test command is `make -C ../.. test` (the app
  folder has no Makefile; the first red run could not start); AC03 no
  longer names a section, since the release rules are under another one.
- 2026-12-08: Done (full lane); change note changes/2026-12-08-release-guard.md.
