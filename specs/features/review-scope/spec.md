---
id: REVIEW-SCOPE
title: Review diff holds only the spec's own files
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/findings.py, plugin/cli/src/specone/trace.py, docs/schemas/findings-scope-1.schema.json, docs/cli-json.md, plugin/skills/review/SKILL.md, plugin/cli/src/specone/templates/skills/]
test: make -C ../.. test-spec SPEC=REVIEW-SCOPE
tests: [plugin/cli/tests/]
depends_on: [CLI-FINDINGS, SKILL-REVIEW, REVIEW-REUSE, REVIEW-BASE, PROOF-INPUTS, HARDENING, FINDINGS-CLOSE, FULL-DIFF]
last_reviewed: 2026-12-24
---

# Review diff holds only the spec's own files

## Purpose

Each review reads a diff that `specone findings scope` writes: every file changed since the spec's last review. When several specs are built on one branch, or other work is merged in, that diff also holds every other spec's changes. In the v0.32 batch, re-reviews after a merge read 300 to 500 files, though the spec under review had changed only a few. Those other changes are reviewed by their own specs. This spec limits the default review diff to the files that belong to the spec under review: its own `code` and `tests` files, files its own commits changed, files that name its AC IDs, and every change no spec can be credited with. Files changed only by other specs' commits are left out and counted. Expected outcome: a re-review after a merge reads only the spec's own changes. Measure: the `changed_files` count and diff size (bytes, and the review step's tokens) of re-reviews in the next batch; target under 30 files where v0.32 had 300 to 500.

## Users and scenarios

- An agent re-reviews spec B after other specs' work was merged into the branch: the diff holds only B's files, and the text says how many files were left out.
- A spec with an empty `code` list is reviewed for the first time: the files its own commits changed are still in the diff.
- A conflict fix in a merge commit, or a commit with no spec scope, is always in the diff.

## Requirements

- When `findings scope` runs without `--task` and `--full`, the system shall write a diff of the kept files only and report how many changed files it left out.
- When a changed file cannot be credited to another spec, the system shall keep it in the diff.
- When git cannot tell which commits changed a file, the system shall keep every changed file, as today.

## Acceptance criteria

### REVIEW-SCOPE-AC01: The default review diff keeps only the spec's files

- **Given** spec B and files changed since the review base (committed, uncommitted or untracked), some changed only by commits whose subject scope names other specs of the project
- **When** `specone findings scope B --json` runs without `--task` and `--full` (with or without `--base`)
- **Then** `changed_files` lists only the kept files (AC02), `diff_file` holds only their diff, and the new integer `left_out` counts the other changed files
- **And** the text adds the line `<n> file(s) left out: changed only by other specs' commits` when `left_out` is above 0
- **And** `secret_files` still lists every changed secret file, kept or not, by path only (HARDENING-AC01)
- **And** with `left_out` 0 the output is the same as today, apart from the `left_out` field

### REVIEW-SCOPE-AC02: Which changed files are kept

- **Given** a file changed since the review base
- **When** `findings scope` decides whether it is kept
- **Then** it is kept when any of these holds:
  - it is under B's `code` or `tests` entries (matched as in REVIEW-REUSE-AC01) or in B's spec folder;
  - a commit whose subject scope names B changed it (any commit reachable from HEAD, among the newest 2,000, as `--task` scans);
  - its current content names one of B's AC IDs (matched as `specone trace` matches them); a file over 8 MB or a secret file is not opened and counts as naming none;
  - a commit between the base and HEAD changed it whose subject has no scope, or a scope that names no spec of the project;
  - a merge commit between the base and HEAD changed it in its own conflict resolution (git's combined diff);
  - it is uncommitted or untracked;
  - it is `.specone/config.toml` (PROOF-INPUTS);
  - an open finding of B names it.
- **And** a subject scope may name several specs, joined by `, ` (for example `chore(A, B): ...`); each named spec counts, and IDs match with case ignored, as `--task` matches them
- **And** when a git call of this check fails, every changed file is kept and `left_out` is 0

### REVIEW-SCOPE-AC03: Other review modes stay as they are

- **Given** any spec
- **When** `findings scope` runs with `--task` or `--full`
- **Then** `--task` (CLI-FINDINGS-AC05) and `--full` (FULL-DIFF-AC01, AC02) list and diff every changed file as today, with `left_out` 0
- **And** in every mode `open_findings`, `base`, `base_from` and `sync_reuse` are computed as today, and `reuse` is not changed by this spec (REVIEW-SKIP changes it)
- **And** the review skill (`plugin/skills/review/SKILL.md` and its placed copy) tells the user the `left_out` count in one line when it is above 0

## Constraints and non-goals

- Proofs stay at least as strong. A left-out file was changed only by commits that name other specs, so their own reviews cover it; it is not B's `code`, `tests` or folder, does not name B's ACs, and B's commits never touched it. Every change no spec owns (no scope, merge conflict fixes, uncommitted work, the config) stays in. `--full`, which the spec sync reads, is unchanged, and so are the mid-batch and final reviews of the whole diff, verify's full `check` and the done guard.
- An open finding's file is always kept: without it, a finding on a file another spec changed could close unseen (FINDINGS-CLOSE-AC02).
- A file another spec owns that B's own commit changed is kept; DRIFT-CHECK then lists that spec's ACs to the reviewer.
- Amends REVIEW-REUSE-AC01 (its clause "`changed_files` still lists every changed file": it now lists the kept files). REVIEW-BASE-AC01 still holds, since the kept files are a subset of the branch's files. REVIEW-REUSE gets a History line; the amend applies only through `specone amend` after approval (D0034).
- Similar tools: GitHub's CODEOWNERS and path-filtered required checks route a change by path; pytest's `--lf` and Bazel's test cache rerun only what a change affects. specone credits by path, commit scope and AC citation, with no new config.
- Non-goal: a flag to see every file. `--full` already shows the whole branch.
- Non-goal: listing the left-out paths; only their count is printed, to save tokens.
- Rename detection stays off: a renamed file is two paths, each checked alone.
- No new dependency.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.

## Glossary

- **Kept file**: a changed file that stays in the review diff (AC02).
- **Left-out file**: a changed file with none of the AC02 marks: changed only by commits whose subject scope names other specs.
- **Subject scope**: the part in parentheses of a Conventional Commits subject, such as `REVIEW-SCOPE` in `feat(REVIEW-SCOPE): ...`.
- **Review base**: the commit `findings scope` diffs from (`base`).

## Open questions

## History

- 2026-12-23: Created (owner: all 8 improvements in v0.32).
- 2026-12-24: Done (full lane); change note changes/2026-12-24-review-scope.md.
