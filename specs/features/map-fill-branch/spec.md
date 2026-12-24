---
id: MAP-FILL-BRANCH
title: map --fill uses a spec branch only when it is based on the current base branch
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [CLI-MAP, BRANCH-BASE, STALE-MAIN]
last_reviewed: 2026-12-24
---

# map --fill uses a spec branch only when it is based on the current base branch

## Purpose

`specone map --fill <ID>` adds the files a spec's branch changed to the spec's `code` and `tests` lists. In code, `fill` in `plugin/cli/src/specone/map.py` takes the first existing branch of `spec_branches` (`feat/<id>`, `fix/<id>`, `specone/<id>`) and measures from its start (`branch_start` in `branch.py`). In v0.31 an old `feat/<id>` branch, not based on the current `main`, was found for two specs. Its old commits held other specs' work, and those files were added to the wrong spec. This spec makes `--fill` use a branch only when the current base branch is in it, and otherwise refuse with a reason, adding nothing.

## Users and scenarios

- The done step runs `specone map --fill <ID> --json` on a spec built on a fresh branch: it fills as today.
- An old branch with the same name exists: `--fill` refuses and says why and how to fix it; the done step shows the message and goes on (as it already does for exit 1).

## Requirements

- When `map --fill` finds a spec branch that does not contain the current base branch tip, the system shall not use that branch.
- When no spec branch contains the base branch tip, the system shall exit 1, name each branch found and why it was not used, and write nothing.
- When a spec branch contains the base branch tip, the system shall fill as before.

## Acceptance criteria

### MAP-FILL-BRANCH-AC01: An old branch adds nothing

- **Given** a git repository with `main`, and a branch `feat/<id>` made from an older `main` commit, so neither the local `main` tip nor the `origin/main` tip is in `feat/<id>`
- **When** `specone map --fill <ID> --json` runs from `main`, from another branch, with `feat/<id>` checked out, or with a detached HEAD
- **Then** it exits 1 with a `specone.error/1` payload whose message names `feat/<id>`, the base it was checked against (for example `main`) and the reason
- **And** the message ends with the fix: `git rebase <base>` then `specone map --fill <ID>`, or delete the branch
- **And** `spec.md` and every other file are unchanged (same bytes), except
  that the spec's `metrics.json` gains one `fill_refused` entry
  (METRICS-SINCE-AC04)

### MAP-FILL-BRANCH-AC02: Which base the check uses

- **Given** a spec branch
- **When** `--fill` checks it
- **Then** the base is the first of `main`, `master` that exists and shares history with the branch (the one `branch_start` measures from)
- **And** the branch passes when it contains the local base tip or the `origin/<name>` tip; a missing `origin/<name>` (deleted or never fetched) means only the local tip is checked
- **And** the check is the same when the spec's start is a recorded `branch_base` (BRANCH-BASE-AC02): a recorded base does not let an old branch through
- **And** with neither `main` nor `master`: when a valid `branch_base` exists (BRANCH-BASE-AC02), it fills from it as today, because there is no base tip to check
- **And** otherwise it exits 1 with today's "no merge base between <branch> and main or master" message, writing nothing

### MAP-FILL-BRANCH-AC03: A fresh branch fills as before

- **Given** a spec branch (`feat/`, `fix/` or `specone/<id>`) that contains the base tip: made from it, rebased on it, with the base merged into it, equal to it (no commits yet), built on a branch that contains it (a batch branch), or made from a local `main` that is behind `origin/main`
- **When** `specone map --fill <ID> --json` runs, with the branch checked out (working-tree changes count), not checked out, or with a detached HEAD
- **Then** the result is exactly what CLI-MAP-AC05 gives today: same `added`, `code`, `tests` and `tests_left_out`
- **And** a branch equal to the base adds nothing and exits 0

### MAP-FILL-BRANCH-AC04: The first usable branch is taken

- **Given** two of `feat/<id>`, `fix/<id>` and `specone/<id>` exist
- **When** `--fill` runs
- **Then** it uses the first one, in `spec_branches` order, that contains the base tip, and reports it in `fill.branch`
- **And** when none does, the exit 1 message names every branch found, in `spec_branches` order, each with one reason: "is not based on the current <base>" or "has no merge base with <base>", where `<base>` is `main` or `master`
- **And** when none exists, it exits 1 with today's "no branch feat/<id>" message

## Constraints and non-goals

- Amends CLI-MAP-AC05: one more exit-1 case (the branch does not contain the current base tip) where it writes nothing; every other part of AC05 stays. CLI-MAP gets a History line.
- Deliberate: a branch made before the base moved on (for example after another pull request merged into `main` and the local `main` was updated) is refused too, because `--fill` cannot tell new base commits from old branch commits. The message says to rebase; after `git rebase main` it fills.
- Either tip is accepted (owner decision): a user who only runs `git fetch` has a local `main` behind `origin/main`. A branch made from that local `main` is accepted, so fetch-only users are not blocked.
- No `main` and no `master` (owner decision): BRANCH-BASE-AC02's fill from a valid recorded `branch_base` is kept, unchecked, because there is no base tip to compare with.
- A `main` with no shared history with the branch (unrelated history) makes the check use `master`, as `branch_start` does.
- With a detached HEAD, even at the branch tip, only committed changes of the branch count; working-tree changes count only when the branch is checked out by name.
- Only local spec branches (`refs/heads/feat|fix|specone/<id>`) are checked; whether their remote copy exists or was deleted does not matter. A local branch left after its PR merged lacks the newer `main` tip, so it is refused like any old branch (AC01).
- The check reads git only (`merge-base --is-ancestor`, `rev-parse`); no fetch, no network, no branch is changed or deleted.
- The done step already shows the message and goes on when `--fill` exits 1 (`plugin/skills/done/SKILL.md` step 1); its "outside git, or no merge base" wording gains "or an old branch" (skill copy regenerated). It does not retry; `code` and `tests` stay as they are until the user rebases and reruns the command from the message. No other command changes; `findings scope` and verify's spec sync are out of scope.
- Paths in the message use the branch names as git gives them; same on Windows. No new dependency.

## Glossary

- **Base tip**: the commit at the end of the base branch (`main` or `master`, or its `origin/` copy) when `--fill` runs.
- **Old branch**: a spec branch that contains neither the local nor the `origin/` base tip.
- **Spec branch**: `feat/<id>`, `fix/<id>` or `specone/<id>`.
- **Batch branch**: a branch holding several specs' work, made from `main`.
- **Merge base**: the newest commit two branches share (see BRANCH-BASE).
- **Detached HEAD**: a checkout of a commit, not of a branch.
- **branch_base**: the start commit recorded for a spec in its state (see BRANCH-BASE-AC01).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-22: Created (v0.32 plan item C2).
- 2026-12-22: Revised after spec review: either base tip accepted, no-main fill from `branch_base` kept, reasons listed, detached HEAD and deleted remote branch named.
- 2026-12-23: METRICS-SINCE (draft) makes an old-branch refusal add one `fill_refused` entry to the spec's `metrics.json` (MAP-FILL-BRANCH-AC01's "every other file is unchanged" then excludes that entry); the AC text here changes only through `specone amend` after METRICS-SINCE is built and approved.
- 2026-12-23: AC01 amended by METRICS-SINCE (built): an old-branch refusal adds one `fill_refused` entry to the spec's `metrics.json`; every other file is unchanged. Needs the owner's re-approval.
- 2026-12-23: MAP-FILL-BRANCH-AC01 amended: METRICS-SINCE: AC01 lets the spec's metrics.json gain one fill_refused entry on an old-branch refusal
- 2026-12-24: Done (full lane); change note changes/2026-12-24-map-fill-branch.md.
