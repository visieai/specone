---
id: STALE-MAIN
title: A spec's branch is measured from the remote main when the local main is behind it
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/branch.py, docs/cli-json.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [BRANCH-BASE]
last_reviewed: 2026-12-10
---

# A spec's branch is measured from the remote main when the local main is behind it

## Purpose

specone measures a spec's branch (quick-lane file count, review scope, verify
diff, `map --fill`) from its recorded `branch_base`, else from the merge base
with the local `main` (or `master`). Many people only run `git fetch`, so their
local `main` stays behind `origin/main`. In the second backend pilot
(2026-12-10) a local `main` 36 files behind made a 3-file spec count 7 files
and refused the quick lane. This change measures from `origin/main` when the
local branch is behind it.

## Acceptance criteria

### STALE-MAIN-AC01: A local main behind the remote one is not used

- **Given** a local `main` that is an ancestor of `origin/main` and not equal to
  it, and a spec branch made from `origin/main` with no recorded `branch_base`
- **When** specone measures the branch (`specone lane <ID> --check`, review
  scope, verify diff, `map --fill`)
- **Then** it uses the merge base with `origin/main` (source
  `merge_base:origin/main`) and counts only the branch's own files; the same
  holds for `master` and `origin/master`

### STALE-MAIN-AC02: Other cases are unchanged

- **Given** a local `main` equal to `origin/main`, ahead of it, diverged from
  it, or no `origin` remote
- **When** specone measures the branch
- **Then** it uses the local branch exactly as before (source
  `merge_base:main`), and a valid recorded `branch_base` still wins in every
  case

## Constraints and non-goals

- specone never fetches or changes any branch; it only reads refs that exist.
- Only the remote named `origin` is considered.
- No new dependency.

## History

- 2026-12-10: Created from pilot finding #1 (owner: "fix it").
- 2026-12-10: Done (quick lane); change note changes/2026-12-10-stale-main.md.
