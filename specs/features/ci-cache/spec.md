---
id: CI-CACHE
title: Warm the pip cache on main
status: active
owner: akmamun
app: cli
code:
  - .github/workflows/cache-warm.yml
  - specs/features/ci-fast/spec.md
tests: []
depends_on: [CI-FAST]
last_reviewed: 2026-12-19
---

# Warm the pip cache on main

## Purpose

CI-FAST turned on the pip cache, but CI no longer runs on `main`, so every cache is saved under a pull request or merge-queue ref that no other run can read. Each new pull request and each merge-queue entry starts cold. A small workflow on push to `main` installs the development tools once per platform, so the cache lives on `main`, where every pull request and merge-queue run can read it.

## Users and scenarios

- A contributor opens a pull request; its `check` and `os-tests` jobs restore pip downloads from the `main` cache instead of downloading them again.

## Requirements

- When a commit lands on `main`, the system shall fill the pip cache for every Python setup that `ci.yml` caches, and run no tests.

## Acceptance criteria

### CI-CACHE-AC01: A cache-only workflow on main

- **Given** `.github/workflows/cache-warm.yml`
- **When** it is read
- **Then** it runs only on push to `main` and on manual dispatch; it has `permissions: contents: read`; it has one job with a matrix of exactly the Python setups `ci.yml` caches (`ubuntu-latest` with 3.11 and 3.15, `macos-latest` and `windows-latest` with 3.11); each entry checks out with `persist-credentials: false`, runs the same SHA-pinned `actions/setup-python` with `cache: pip` and `cache-dependency-path: requirements-dev.txt`, and runs only `python -m pip install --require-hashes -r requirements-dev.txt`; it runs no tests and `ci.yml` is unchanged

### CI-CACHE-AC02: The warm job saves the keys CI restores

- **Given** `.github/workflows/cache-warm.yml` and `.github/workflows/ci.yml`
- **When** each `actions/setup-python` step with `cache: pip` is compared
- **Then** for every runner OS and Python version that a `ci.yml` job caches there is one warm entry with the same `runs-on`, `python-version`, `cache` and `cache-dependency-path`, and the warm job has no entry that `ci.yml` does not cache, so the cache keys the warm job saves are the ones CI restores

## Constraints and non-goals

- Owner decision 2026-12-19: this replaces the part of CI-FAST-AC03 that meant "no workflow runs on push to main" for cache warming only; `ci.yml` itself keeps `on:` with only `pull_request` and `merge_group`.
- The warm job runs no tests, lint or builds, so it is not a duplicate CI run; each entry takes about a minute.
- The matrix must change whenever `ci.yml` caches another Python setup; the AC02 test compares the two files.
- After the merge, the first pull request's `check` and `os-tests` logs are checked for a pip cache hit and the result is noted in `docs/PROGRESS.md` (owner decision 2026-12-19; not an AC, because it can only be seen after the merge).
- The warm job sets `timeout-minutes: 10` and `strategy.fail-fast: false`, as `ci.yml` does: a stuck run stops, and one failed platform does not cancel the others (owner, 2026-12-19, spec sync).
- No new dependency and no new action: the same pinned `actions/checkout` and `actions/setup-python` as `ci.yml`.

## Glossary

- **Cache scope:** GitHub Actions lets a run read caches saved on its own ref and on the base branch (`main`), not on other pull requests' refs.

## Open questions

## History

- 2026-12-19: Created.
- 2026-12-19: AC02 changed from a post-merge cache hit to a pre-merge key check (owner).
- 2026-12-19: Done (quick lane); change note changes/2026-12-19-ci-cache.md.
- 2026-12-21: The AC02 test reads the CI-QUEUE-MACOS `runs-on` as both runners it uses (the macOS entry runs on `ubuntu-latest` in the merge queue, a setup `check` already caches). AC text unchanged.
- 2026-12-22: The AC02 test reads the CI-DOCS-FAST `runs-on` as both runners the macOS entry uses (`macos-latest` and `ubuntu-latest`) and rejects any other `runs-on` with `github.` or `needs.`. AC text unchanged.
- 2026-12-24: GUARD-WINDOWS-AC03 adds a manual `workflow_dispatch` trigger to `ci.yml`; the AC01 test that pins `ci.yml`'s triggers accepts it. AC text unchanged.
