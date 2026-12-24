---
id: DONE-SHARED-FILES
title: Shared batch files never make another spec's proof stale
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [DONE-LEAN, CLI-WORKFLOW, PROOF-INPUTS, HARDENING]
last_reviewed: 2026-12-24
---

# Shared batch files never make another spec's proof stale

## Purpose

specone keeps a verify run valid only while no real file changes after it. Today a commit of another spec's done files (its `spec.md` status and History, its `pr.md`, its change note) voids every spec's verify run. In one batch, that cost all 16 specs a full verify round. This change ignores those files for the verify run. The end review follows REVIEW-REUSE's rule, which already ignores every file outside the spec's own files. Every other file still voids the verify run.

## Users and scenarios

- A batch closes spec A and commits A's done files (`spec.md` with new status and History, `pr.md`, change note); specs B to P keep their verify run and review and move to `done`.

## Requirements

- When only shared batch files (see Glossary) changed since a verify run's commit, the system shall count the run as at HEAD.
- When any other file changed since that commit, the system shall count the run as stale, as today.
- When the done guard checks the end review, the system shall use only REVIEW-REUSE's rule.

## Acceptance criteria

### DONE-SHARED-FILES-AC01: Shared batch files keep the verify run current

- **Given** spec B in `verifying` with a passing verify run at commit C
- **And** a later commit changes only some of: any spec's `<specs_dir>/<folder>/pr.md` or `<specs_dir>/<folder>/changes/<name>.md`; another spec's `spec.md` whose AC and test-field hashes (HARDENING-AC03) are the same at C and at HEAD; any spec's `state.json` or `metrics.json`; another spec's `review.sarif`
- **When** B moves to `done`
- **Then** `done_verify_missing` is not raised for those files
- **And** `specone testrun B --phase verify --cmd "<test>" --skip-proven` exits 0 with `skipped: "proven"` when the proving run's commit is C
- **And** the same holds when those files were added or deleted, or renamed with both old and new paths shared files

### DONE-SHARED-FILES-AC02: Every other file still makes the verify run stale

- **Given** the setup of AC01, but the commit also changes one of:
  - a code or test file;
  - any docs file (for example `docs/PROGRESS.md` or `README.md`);
  - another spec's `spec.md` whose AC or test-field hash changed, its `design.md`, or any other file of it;
  - a file under `changes/` that is nested (`changes/a/b.md`) or not `.md`;
  - `.specone/config.toml`;
  - a rename from a shared file to any other path, or from any other path to a shared file (for example `src/x.py` to `<specs_dir>/a/pr.md`).
- **When** B moves to `done`
- **Then** `done_verify_missing` is raised as today
- **And** `done_review_missing` follows REVIEW-REUSE-AC03 only: this spec adds no rule for the end review

### DONE-SHARED-FILES-AC03: Paths are matched exactly

- **Given** paths from `git diff --name-only -z --no-renames --relative`, relative to the project root, with `/` separators on every OS, so a rename lists both its old and new path
- **When** they are checked
- **Then** a path matches only by exact, case-sensitive text
- **And** `pr.md`, `spec.md` or `changes/*.md` match only one folder below `specs_dir`
- **And** when `git diff` fails, or the recorded commit is not a commit ID, the run is stale, as today

## Constraints and non-goals

- Extends DONE-LEAN-AC02 (the proving run) and the "counts as at HEAD" run rule of CLI-WORKFLOW-AC03. It amends DONE-LEAN's Constraint "only the files the done step itself writes are exempt". Each amended spec gets a History line.
- One rule for the review: the end review counts at HEAD only by REVIEW-REUSE-AC03 (no changed file under the spec's `code` or `tests` entries or in its folder), plus today's runtime files and own done files (DONE-LEAN-AC01). The shared batch files of this spec are not added to the review check (`review_at_head`). Reason: one rule, so `findings scope` and the done guard never disagree.
- Code today: the at-HEAD check is `unchanged_since` (`plugin/cli/src/specone/workflow.py:617`). It allows `review.sarif` and the files `not_proof_file` skips (`tools.py:279`).
- The rule applies only to the verify run's at-HEAD check (`unchanged_since`). `not_proof_file`, `not_feature_file`, the dirty list, `findings scope` and the quick-lane count are unchanged.
- No fixed project path (such as a progress notes file) is shared: specone ships to every project, and such a file may be read by a project's tests. Every docs file still makes the verify run stale.
- The at-HEAD diff turns off rename detection, whatever the user's `diff.renames` setting is. Reason: with renames on, `--name-only` prints only the new path, so a deleted code file could hide behind a shared path.
- The spec's own `pr.md` and `changes/*.md` are allowed for the verify run too, since they are written after verify.
- Another spec's `spec.md` counts as shared only with unchanged AC and test-field hashes. Reason: closing spec A writes A's status and History; without this, the batch scenario still makes every other spec stale.
- `dirty_feature_files` and the `done_uncommitted` refusal do not change: uncommitted shared files still block `done` as today. A verify run recorded while a shared file is uncommitted still has `dirty` true and does not count (CLI-WORKFLOW-AC03).
- Known gap: a `check` or `test` that reads another spec's files can fail at HEAD while the earlier run still counts. Accepted because CI runs the full check on the PR.
- The check only reads `git diff` and writes nothing, so a re-run gives the same answer for the same HEAD. Parallel done moves in one work tree are not supported, as today.
- No new dependency.

## Glossary

- **Shared batch files**: every spec's `<specs_dir>/<folder>/pr.md`, `<specs_dir>/<folder>/changes/<name>.md`, `state.json` and `metrics.json`; another spec's `<specs_dir>/<folder>/review.sarif`; another spec's `<specs_dir>/<folder>/spec.md` with unchanged AC and test-field hashes.
- **Verify run**: a passing `verify` run recorded by `specone testrun` that proves the code at its commit.
- **End review**: the review recorded at the end of the build, before verify.
- **At HEAD**: a run counts at HEAD when only allowed files changed between its commit and the current commit.
- **`specs_dir`**: the folder that holds one sub-folder per spec (`specs/features` by default).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-22: Created (v0.32 plan item B3).
- 2026-12-22: Spec review applied: another spec's spec.md with unchanged hashes is shared; renames turned off; dirty runs, doc-lint gap, review.sarif and part-way failure named.
- 2026-12-22: Amended (owner decision 2026-12-22): one rule; `docs/PROGRESS.md` is no longer a shared file; this spec covers only the verify run, and the end review follows REVIEW-REUSE-AC03 only (fixes the AC02 conflict with REVIEW-REUSE-AC03).
- 2026-12-22: DONE-SHARED-FILES-AC01, DONE-SHARED-FILES-AC02, DONE-SHARED-FILES-AC03 amended: Owner decision 2026-12-22: one rule; PROGRESS.md dropped; verify run only, review follows REVIEW-REUSE-AC03
- 2026-12-24: DONE-SHARED-FILES-AC01 amended (owner decision 2026-12-24, v0.32 batch close): another spec's `review.sarif` is a shared batch file, so reviewing several specs one after another keeps each spec's verify run current.
- 2026-12-24: DONE-SHARED-FILES-AC01 amended: v0.32 batch close (2026-12-24): another spec review.sarif is a shared batch file (owner decision)
- 2026-12-24: Done (full lane); change note changes/2026-12-24-done-shared-files.md.
