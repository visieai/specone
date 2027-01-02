---
id: BRANCH-BASE
title: Measure a spec's branch from where it started
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/branch.py, plugin/cli/src/specone/workflow.py, plugin/cli/src/specone/findings.py, plugin/cli/src/specone/map.py, docs/cli-json.md, docs/schemas/branch-1.schema.json, docs/schemas/move-1.schema.json, docs/schemas/state-1.schema.json, docs/schemas/state-list-1.schema.json, plugin/cli/src/specone/secrets.py]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: []
last_reviewed: 2026-12-09
---

# Measure a spec's branch from where it started

## Purpose

specone measures a spec's branch from its merge base with `main` in five
places: the quick-lane file count, the review scope, the verify diff, the
task-commit count and `map --fill`. When the branch starts on top of other
unmerged work (a setup branch, for example), those commits count as the
spec's own. On 2026-12-08 a 2-file pilot feature counted 6 files, its review
saw the setup files, and `map --fill` added them to the spec. This change
records where the spec's branch started and measures from there.

## Users and scenarios

- A developer starts a spec's branch on top of an unmerged setup branch: the
  quick-lane count, the review, the verify diff, the task count and
  `map --fill` see only the spec's own changes.
- A spec whose branch started from `main`, or an older spec with no recorded
  start, is measured from `main` as before.

## Requirements

- When `specone branch <ID>` creates or recreates the spec's branch, the
  system shall record the commit it started from.
- When the system measures the spec's branch, it shall start at that commit
  while it is valid, and at the merge base with `main` otherwise.

## Acceptance criteria

### BRANCH-BASE-AC01: The branch's start is recorded

- **Given** a spec and a current commit (HEAD)
- **When** `specone branch <ID>` creates the spec's branch, or recreates it
  from the current commit
- **Then** the spec's `state.json` records `branch_base`, the full hash of
  HEAD at that moment, and the `specone.branch/1` output includes it; with
  `--dry-run` nothing is recorded, and switching to the spec's existing
  branch keeps the recorded value (a missing value stays missing)

### BRANCH-BASE-AC02: Measures start at the recorded start

- **Given** a spec whose branch started on a commit that `main` does not
  contain, with a valid `branch_base`
- **When** `specone lane <ID> quick --check`, `specone findings scope <ID>`,
  `specone findings scope <ID> --full`, the task-commit count of the task
  review guard and `specone map --fill <ID>` run
- **Then** each counts or lists only the changes since `branch_base`, and
  `map --fill` works even when the project has no local `main` branch

### BRANCH-BASE-AC03: Without a valid start, main is used as before

- **Given** a spec with no `branch_base`, or one that is not valid
- **When** the same commands run
- **Then** each measures from the merge base with `main` and gives the same
  result as before this change

## Constraints and non-goals

- `branch_base` is valid when it has the CLI's commit format, is an ancestor
  of the spec's branch tip (the branch ref when it is not checked out, else
  HEAD), is not older than the branch's merge base with `main`, and, once
  the spec has a matched red run, is an ancestor of (or equal to) that run's
  commit, so a start recorded after the tests were written never counts. So when
  `main` is merged into the branch, the measure moves forward to the newer
  merge base and `main`'s merged work stays out, as today.
- The review base order stays: `--base`, the last review, then the branch's
  start (`branch_base` when valid, else the merge base with `main`), then the
  first red run. The REVIEW-BASE-AC01 comparison (a last review older than
  the start) uses the same start.
- `--task` scopes are unchanged; with a build start (`since`), the task
  count keeps using it.
- `branch_base` is written only by `specone branch` (create or reset); when
  HEAD has no commit, nothing is recorded and the branch step still works.
- Specs created before this change have no `branch_base` and keep the `main`
  measure; nothing is migrated or guessed.
- No new dependency.

## Glossary

- **Merge base**: the newest commit that both the spec's branch and `main`
  contain; where the branch left `main`.
- **`branch_base`**: the commit recorded in `state.json` when `specone
  branch` created the spec's branch.
- **Quick lane**: the short build path for small specs, with file and AC
  limits checked by `specone lane --check`.
- **Review scope**: the diff and file list a review reads
  (`specone findings scope`).

## History

- 2026-12-08: Created (pilot friction, `docs/research/pilot-website-2026-12-08.md`; owner chose "base recorded at branch time").
- 2026-12-09: Spec review applied: the five measures named in AC02, AC01 made exact, the fallback split into AC03, merging `main` into the branch and the review base order covered in Constraints, glossary added.
- 2026-12-09: Constraints (end review F5, security): a valid `branch_base` must also come before the spec's first matched red run.
- 2026-12-09: Done (full lane); change note changes/2026-12-09-branch-base.md.
- 2026-12-20: BRANCH-BASE-AC01 amended by FIX-BATCH-FOUR-AC06 (owner approval of FIX-BATCH-FOUR, D0034).
- 2027-01-01: Amended by CLI-MAP: BRANCH-BASE-AC03: without a valid start, `map --fill` still measures from the merge base with `main`, but it returns only the files that the spec's own commits changed (and, with the branch checked out, uncommitted changes to tracked files), which can be fewer than before (closes CLI-MAP F3). AC text unchanged.
