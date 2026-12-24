---
id: REVIEW-REUSE
title: Reuse a spec's last review when a change does not touch its files
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [CLI-FINDINGS, FLOW-TRIM, DONE-LEAN, PROOF-INPUTS, CLI-WORKFLOW, HARDENING, DONE-SHARED-FILES, VERIFY-ONCE]
last_reviewed: 2026-12-24
---

# Reuse a spec's last review when a change does not touch its files

## Purpose

Today `specone findings scope <ID>` reuses a spec's last review only when no file at all changed since it. The done guard uses the same rule. In the v0.31.0 batch, a two-file change to one module made all 16 specs need a new review; 15 reviewers said nothing in the diff was theirs. This change reuses a spec's last review when no changed file is in the spec's `code`, `tests` or own folder. So only the specs a change touches get a reviewer.

## Users and scenarios

- A batch fixes one file listed in spec A's `code`: only spec A is reviewed again; specs B to P reuse their review and can move to `done`.

## Requirements

- When every file changed since a spec's last end review is outside the spec's `code`, `tests` and own folder, and its ACs are unchanged, the system shall report `reuse` true.
- When the spec moves to `done`, the system shall accept a review that `findings scope` would reuse.
- When a spec lists no `code` and no `tests`, the system shall reuse only as today.

## Acceptance criteria

### REVIEW-REUSE-AC01: Reuse when the change is outside the spec's files

- **Given** spec B with an end review at commit C (`last_review`) and ACs unchanged (`same_review_spec`)
- **And** B's front matter `code` and `tests` are the same as at C (empty lists allowed)
- **And** files changed since C (committed or not), none of which is a kept file of B by REVIEW-SCOPE-AC02 with C as the base (REVIEW-SKIP-AC01): not under B's entries or in B's folder, not changed by B's commits, and not naming B's AC IDs
- **When** `specone findings scope B --json` runs (no `--task`, `--full` or `--base`)
- **Then** `reuse` is true, the text says "no change to this spec's files since the last review; reuse its result", and `changed_files` lists the review's kept files (REVIEW-SCOPE-AC02), with `left_out` counting the rest
- **And** when no file changed at all, the text stays "nothing changed since the last review; reuse its result"
- **And** an entry matches as in `module_files` (`_folder_glob`): a file path exactly, a folder (with or without a trailing `/`) everything below it, a glob by its pattern
- **And** an entry with no glob characters also matches every path below `<entry>/`, whether or not that folder exists now
- **And** paths are compared with `/` on every OS, case-sensitively
- **And** B's own `review.sarif`, B's `spec.md` while `same_review_spec` holds, B's `pr.md` and B's `changes/*.md` do not count as changes in B's folder

### REVIEW-REUSE-AC02: No reuse when the spec's files or proof inputs change

- **Given** the setup of AC01 with one change
- **When** `findings scope B --json` runs
- **Then** `reuse` is false when any of these holds:
  - a changed file is a kept file of B (REVIEW-SKIP-AC01), such as one under B's `code` or `tests` or in B's folder (other than the files AC01 exempts);
  - a file was renamed or deleted and its old or new path is under them (renames are read with both paths);
  - `.specone/config.toml` changed (PROOF-INPUTS-AC05);
  - a secret file anywhere in the repo was changed, renamed or copied (HARDENING-AC01);
  - B's ACs changed, or B's `code` or `tests` list differs from the one at C;
  - a `code` or `tests` entry is empty, absolute or contains `..`;
  - there is no last review;
  - `--task`, `--full` or `--base` is given.
- **And** when B lists no `code` and no `tests`, `reuse` follows the same kept-file rule, and any uncommitted or untracked feature file turns it off (REVIEW-SKIP-AC02)
- **And** when `git diff` from C fails (for example, C no longer exists after a rebase), `reuse` is false
- **And** outside git, `findings scope` exits with its error as today

### REVIEW-REUSE-AC03: The done guard accepts a reusable review

- **Given** spec B whose `findings scope` gives `reuse` true by AC01
- **When** B moves to `done`
- **Then** `done_review_missing` is not raised for those changes, by the kept-file rule of AC01 (REVIEW-SKIP-AC03), and is raised in every case of AC02 inside git, as today
- **And** both end-review lenses must be recorded, neither in `dirty_lenses`, and the AC01 rule must hold from each lens's recorded commit to HEAD
- **And** outside git, the done guard keeps its rule (both lenses recorded)
- **And** the move to `done` is still refused while feature files have uncommitted changes (CLI-WORKFLOW-AC03), even when no changed file is B's
- **And** `findings scope` and the done guard use one shared function that takes the changed paths, so they never disagree; scope passes committed plus working-tree changes, the done guard passes C to HEAD

## Constraints and non-goals

- Amends CLI-FINDINGS-AC05's `reuse` rule and the "counts as at HEAD" review rule of CLI-WORKFLOW-AC03 and DONE-LEAN-AC01; each gets a History line.
- Code today: the reuse line is in `findings_scope` (`plugin/cli/src/specone/findings.py`, about line 1952); the done guard is `review_at_head` (`plugin/cli/src/specone/workflow.py:889`), through `unchanged_since`.
- Risk cover (v0.32 plan): review reuse never skips tests: verify still runs the full `check` (VERIFY-ONCE); the mid-batch and final reviews read the whole diff.
- Known gap, accepted by the owner: code a spec depends on but does not list (for example another spec's file that B imports) never forces B's review again. Reason: the mid-batch and final reviews read the whole diff. No new `specone validate` warning is added.
- Paths are compared case-sensitively, as git reports them. A `code` entry written in another case than the file in git does not match, so reuse may be true; the same batch-review cover applies.
- With `--base`, reuse is off: the diff starts at that base, not at C.
- With `reuse` true, verify may skip its spec sync (FLOW-TRIM-AC05) as today; its other conditions do not change.
- A spec folder that was moved or renamed since the review counts as a change in the spec's folder (no reuse).
- Verify runs keep their own rule (`unchanged_since`, with DONE-SHARED-FILES); this spec changes only the review.
- The rule only reads git and `review.sarif` and writes nothing new, so re-runs give the same answer for the same tree. A `review.sarif` that cannot be read (for example half-written by another session) makes `findings scope` and the done guard fail with today's error, so nothing is reused.
- No new dependency.

## Glossary

- **End review**: the review recorded in `review.sarif` `last_review`, not a per-task review.
- **Reuse**: `findings scope` says the last end review still holds, so no reviewer runs.
- **Done guard**: the checks `specone state set <ID> done` runs before it allows the move (CLI-WORKFLOW-AC03).
- **Lens**: one of the two end-review passes (spec compliance and security), each recorded with its own commit.
- **Dirty lens**: a lens recorded while feature files had uncommitted changes; it does not count.
- **Proof input**: a file whose change voids a review or run although no spec lists it, such as `.specone/config.toml`.
- **Spec's folder**: the folder holding its `spec.md`, for example `specs/features/b/`.
- **Front matter `code` / `tests`**: the lists of files, folders or globs a spec owns, at the top of its `spec.md`.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-22: Created (v0.32 plan item B2).
- 2026-12-22: Spec review applied: done files exempt in own folder; outside git, --base, list changes, bad entries, per-lens commits, dirty tree and case named; import gap kept by owner.
- 2026-12-22: Amended by EARLY-SYNC-AC04: the Constraints line on the verify sync skip no longer holds; verify skips only on `sync_reuse`. AC text unchanged. No AC changed.
- 2026-12-23: Amended by REVIEW-SCOPE-AC01: REVIEW-REUSE-AC01: `changed_files` lists only the review's kept files, not every changed file; `left_out` counts the rest. Applies only through `specone amend` after the owner approves REVIEW-SCOPE. AC text unchanged.
- 2026-12-23: Amended by REVIEW-SKIP-AC01/AC03: REVIEW-REUSE-AC01, REVIEW-REUSE-AC02, REVIEW-REUSE-AC03: reuse uses REVIEW-SCOPE's kept-file rule (files B's commits changed or that name B's AC IDs also block reuse; a spec with no `code` or `tests` may reuse), and the done guard uses the same rule. Applies only through `specone amend` after the owner approves REVIEW-SKIP. AC text unchanged.
- 2026-12-23: Changed by REVIEW-SCOPE-AC01: REVIEW-REUSE-AC01: AC text now says `changed_files` lists the review's kept files and `left_out` counts the rest.
- 2026-12-23: REVIEW-REUSE-AC01 amended: REVIEW-SCOPE-AC01 (approved): the default review's changed_files now lists only the kept files, and left_out counts the rest, so REVIEW-REUSE-AC01's clause "changed_files still lists every changed file" is updated to match.
- 2026-12-23: Changed by REVIEW-SKIP-AC01/AC02/AC03: REVIEW-REUSE-AC01, REVIEW-REUSE-AC02, REVIEW-REUSE-AC03: AC text now says reuse uses REVIEW-SCOPE's kept-file rule from C (files B's commits changed or that name B's AC IDs also block reuse), a spec with no `code` or `tests` may reuse, and the done guard uses the same rule.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-review-reuse.md.
