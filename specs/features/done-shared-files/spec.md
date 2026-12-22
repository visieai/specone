---
id: DONE-SHARED-FILES
title: Shared batch files never make another spec's proof stale
status: draft
owner: akmamun
app: cli
code: []
tests: []
depends_on: [DONE-LEAN, CLI-WORKFLOW, PROOF-INPUTS, HARDENING]
last_reviewed: 2026-12-22
---

# Shared batch files never make another spec's proof stale

## Purpose

specone keeps a verify run and end review valid only while no real file changes after them. Today a commit of shared batch notes, such as `docs/PROGRESS.md` or another spec's `pr.md`, voids every spec's proof. In one batch, that cost all 16 specs a full verify and review round. This change ignores those notes, for both the verify run and the review. Every other file still voids the proof.

## Users and scenarios

- A batch commits `docs/PROGRESS.md` and spec A's done files (`spec.md` with new status and History, `pr.md`, change note); specs B to P keep their verify run and review and move to `done`.

## Requirements

- When only the shared batch files (see Glossary) changed since a verify run's or end review's commit, the system shall count it as at HEAD.
- When any other file changed since that commit, the system shall count the run or review as stale, as today.

## Acceptance criteria

### DONE-SHARED-FILES-AC01: Shared batch files keep verify and review current

- **Given** spec B in `verifying` with a passing verify run and an end review at commit C
- **And** a later commit changes only some of: `docs/PROGRESS.md`; another spec's `<specs_dir>/<folder>/pr.md` or `<specs_dir>/<folder>/changes/<name>.md`; another spec's `spec.md` whose AC and test-field hashes (HARDENING-AC03) are the same at C and at HEAD; any spec's `state.json` or `metrics.json`
- **When** B moves to `done`
- **Then** neither `done_verify_missing` nor `done_review_missing` is raised for those files
- **And** `specone testrun B --phase verify --cmd "<test>" --skip-proven` exits 0 with `skipped: "proven"` when the proving run's commit is C
- **And** the same holds when those files were added or deleted, or renamed with both old and new paths shared files

### DONE-SHARED-FILES-AC02: Every other file still makes the proof stale

- **Given** the setup of AC01, but the commit also changes one of:
  - a code or test file;
  - any other docs file (for example `docs/ROADMAP.md`, `README.md`, `docs/PROGRESS.md.bak`, `docs/sub/PROGRESS.md`);
  - another spec's `spec.md` whose AC or test-field hash changed, its `design.md`, or any other file of it;
  - a file under `changes/` that is nested (`changes/a/b.md`) or not `.md`;
  - `.specone/config.toml`;
  - a rename from a shared file to any other path, or from any other path to a shared file (for example `src/x.py` to `docs/PROGRESS.md`).
- **When** B moves to `done`
- **Then** `done_verify_missing` and `done_review_missing` are raised as today
- **And** B's own `spec.md` still counts only for the review and only with unchanged AC hashes (DONE-LEAN-AC01, HARDENING-AC03)

### DONE-SHARED-FILES-AC03: Paths are matched exactly

- **Given** paths from `git diff --name-only -z --no-renames --relative`, relative to the project root, with `/` separators on every OS, so a rename lists both its old and new path
- **When** they are checked
- **Then** a path matches only by exact, case-sensitive text
- **And** `docs/PROGRESS.md` matches only at the project root (not the git root when the project is a sub-folder)
- **And** `pr.md`, `spec.md` or `changes/*.md` match only one folder below `specs_dir`
- **And** when `git diff` fails, or the recorded commit is not a commit ID, the run or review is stale, as today

## Constraints and non-goals

- Extends DONE-LEAN-AC01 and AC02 (the proving run), and the "counts as at HEAD" rule of CLI-WORKFLOW-AC03. It amends DONE-LEAN's Constraint "only the files the done step itself writes are exempt". Each amended spec gets a History line.
- Code today: the at-HEAD check is `unchanged_since` (`plugin/cli/src/specone/workflow.py:615`). It allows `review.sarif`, the files `not_proof_file` skips (`tools.py:279`) and, for the review only, the spec's own done files (`_done_file`).
- The rule applies only to the at-HEAD check (`unchanged_since`). `not_proof_file`, `not_feature_file`, the dirty list, `findings scope` and the quick-lane count are unchanged.
- Risk cover (v0.32 plan): beyond the files allowed today, only the shared batch files are added; every other file, docs included, still makes the proof stale.
- The at-HEAD diff turns off rename detection, whatever the user's `diff.renames` setting is. Reason: with renames on, `--name-only` prints only the new path, so a deleted code file could hide behind a shared path.
- The spec's own `pr.md` and `changes/*.md` already count for the review (DONE-LEAN-AC01); this spec also allows them for the verify run, since they are written after verify.
- Another spec's `spec.md` counts as shared only with unchanged AC and test-field hashes. Reason: closing spec A writes A's status and History; without this, the batch scenario still makes every other spec stale.
- `dirty_feature_files` and the `done_uncommitted` refusal do not change: uncommitted shared files still block `done` as today.
- A verify run or end review recorded while a shared batch file is uncommitted still has `dirty` true and does not count (CLI-WORKFLOW-AC03). Reason: the dirty check guards what the run saw; only committed shared files are allowed.
- Known gap: a `check` or `test` that reads these docs (for example a markdown linter or link check) can fail at HEAD while the earlier run still counts. Accepted because CI runs the full check on the PR.
- Another spec's `review.sarif` still makes the proof stale. Reason: specone expects `review.sarif` to be git-ignored, as in this repo.
- The check only reads `git diff` and writes nothing. So a done step that fails part-way, or a re-run, gives the same answer for the same HEAD.
- Parallel done moves in one work tree are not supported, as today. Paths come from git with `-z`, so CRLF and quoting do not apply.
- `docs/PROGRESS.md` is a fixed path; a project without it loses nothing. A setting for more paths is not added.
- `findings scope` `reuse` is REVIEW-REUSE's rule, not this spec's.
- No new dependency.

## Glossary

- **Shared batch files**: `docs/PROGRESS.md`; every spec's `<specs_dir>/<folder>/pr.md`, `<specs_dir>/<folder>/changes/<name>.md`, `state.json` and `metrics.json`; another spec's `<specs_dir>/<folder>/spec.md` with unchanged AC and test-field hashes.
- **Verify run**: a passing `verify` run recorded by `specone testrun` that proves the code at its commit.
- **End review**: the review recorded at the end of the build, before verify.
- **At HEAD**: a run or review counts at HEAD when only allowed files changed between its commit and the current commit.
- **`specs_dir`**: the folder that holds one sub-folder per spec (`specs/features` by default).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-22: Created (v0.32 plan item B3).
- 2026-12-22: Spec review applied: another spec's spec.md with unchanged hashes is shared; renames turned off; dirty runs, doc-lint gap, review.sarif and part-way failure named.
