# Faster CI for many small pull requests: a merge queue and fewer OS runs

**Triage 2026-12-12 (v0.21.0 plan in `docs/PROGRESS.md`):** The merge queue is on; skipping OS runs for docs-only changes goes into v0.21.0 as CI-HYGIENE.

**Closed 2026-12-20 (proposals audit): shipped. Item 1: `merge_group` in `ci.yml` and the `merge-queue-main` ruleset; item 2: CI-HYGIENE (v0.21.0).**

**Earlier status (closed, see the line above): proposed 2026-12-08 (owner: "write the proposal with merge
queue").** Decide at the next checkpoint (D0034).

## Problem

`main` requires every pull request to be up to date with `main` before it
merges. On 2026-12-08 eight pull requests landed in a row (#49 to #58), and
each merge sent the open ones back for `update-branch` and another full CI
run (about 5 to 8 minutes each, with macOS and Windows). Most of the waiting
that day came from this rule, not from failures.

Docs-only pull requests also run the full matrix, including the macOS and
Windows test jobs, although only code and tests can change what those jobs
check.

## Proposal

1. **GitHub merge queue instead of "require branches to be up to date".**
   A ready pull request is added to the queue. GitHub tests it on top of
   `main` and the pull requests ahead of it, then merges it. Nobody runs
   `update-branch`, and the safety of the strict rule stays: what merges was
   tested as it will be on `main`.
   - Repository setting (owner): turn on the merge queue in the `main`
     branch rule, with the same required checks; turn off "require branches
     to be up to date".
   - Workflow change: add `merge_group:` to the `on:` triggers of
     `.github/workflows/ci.yml`, so the required checks run for the queue.
   - Use: `gh pr merge <n> --merge --auto` (or "Merge when ready") puts a
     pull request in the queue.
2. **Skip the macOS and Windows test jobs when no code changed.** A first
   job lists the changed files with plain `git diff` (no new dependency).
   The `os-tests` jobs run only when the change touches `plugin/cli/src/`,
   `review/src/`, `scripts/`, a test folder, the `Makefile`,
   `requirements-dev.txt` or `.github/workflows/`. GitHub counts a skipped
   job as passed for required checks, so pull requests are not blocked.
   `check` (3.11 and 3.15) and `mass` always run, because many tests read
   the docs, skills and specs (versions in the README, the release rules in
   `CONTRIBUTING.md`, the skill contract tests, the link check). In the merge
   queue and on `main`, every job runs.

## Not proposed

- `paths-ignore` for Markdown on the whole workflow: required checks would
  never report and pull requests would wait forever; and in this repository
  Markdown is tested.
- Turning the strict rule off without a queue: simpler, but two pull
  requests that pass alone could break `main` together. The release
  workflow would catch it at tag time, which is late.

## Trade-offs

- Merge queue: each queued pull request runs CI once more on the queue's
  temporary branch; merges become automatic once the checks pass, so the
  owner merges by adding a pull request to the queue rather than at the end.
- OS skip: a docs-only change that breaks only on Windows (for example a
  path in a test fixture written in Markdown) would be found at the merge
  queue or on `main`, not on the pull request.

## Size

Small: a repository setting, one trigger line, and one small job plus two
`if:` lines in `ci.yml`, with a test that reads the workflow (like the
existing CI tests in `plugin/cli/tests/test_dist.py`). One spec, quick lane.

## Precedent

Large open-source projects use both patterns: a "did source change" job
that skips build and test jobs for docs-only changes (CPython), path-based
job selection (Kubernetes), and merge queues or merge bots instead of the
strict up-to-date rule.
