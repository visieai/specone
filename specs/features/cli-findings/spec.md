---
id: CLI-FINDINGS
title: Review findings: format, SARIF file and blocker guard
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/findings.py]
tests: [plugin/cli/tests/test_findings.py]
depends_on: [CLI-STATE]
last_reviewed: 2026-12-02
---

# Review findings: format, SARIF file and blocker guard

## Purpose

Review findings are stored in one file per spec, `review.sarif`, using the
SARIF 2.1.0 standard. Other tools, and the paid product, can then read them
(D0015). The CLI checks every finding's fields. It refuses to move a spec on
while a blocker finding is still open.

## Users and scenarios

- The review skill records each reviewer's findings with `specone findings add`.
- The user waives a blocker with a reason, using `specone findings waive`.

## Requirements

- When findings are recorded, the system shall check every field and store them as SARIF 2.1.0.
- When open blockers remain, the system shall refuse to move the spec forward to `verifying`.
- When a finding is waived, the system shall record who waived it, why and when.

## Acceptance criteria

### CLI-FINDINGS-AC01: Record findings

- **Given** reviewer output for one lens
- **When** `specone findings add <id> --lens <lens>` runs
- **Then** each finding has lens, severity (blocker, major, minor or nit), file and line, the AC if any, summary, evidence and `verified` (false in Phase 1); file and line may be left out only when the finding names an AC; the file must be a file (not a folder) in the project's working tree or known to the current branch's git history (a deleted file), and the line inside that file (not checked for a file over 8 MB); an invalid finding is rejected with exit code 1 and the JSON output names the failing field; an open finding of the same lens that this run no longer reports is marked fixed, with `fixed_by`, only when its file (or, for a finding without a file, the project's feature files) changed since it was last reported, and otherwise stays open and is listed in `kept_open` (FINDINGS-CLOSE); and before anything is written, text in `summary` and `evidence` that matches a known secret value pattern (private key blocks, common access key and token formats) is replaced by `***`; a finding may also carry `drift_ac`, an AC ID of another spec of the project, only with lens `spec-compliance` and severity `minor` or `nit` (DRIFT-CHECK-AC02); an input item may instead be a fixed claim, `"fixed": true` with `same_as` and `evidence` (FIX-FIRST-AC02), and each stored finding has `seen_commit` and, while claimed, `fix_claim` (FIX-FIRST-AC01)

### CLI-FINDINGS-AC02: SARIF file

- **Given** recorded findings
- **When** they are written
- **Then** `review.sarif` next to `spec.md` is valid SARIF 2.1.0: blocker and major are `error`, minor is `warning` and nit is `note`; each result has `ruleId` (`<lens>/<slug>`), `level`, `message.text`, and `locations` when a file is given; `tool.driver.name` is `specone`; specone's own fields are under `properties`; and a `fixed` finding is written with `kind` `pass` and `level` `none` (FLOW-SHIP-AC04)

### CLI-FINDINGS-AC03: Open blockers stop the spec until fixed or waived

- **Given** open blocker findings
- **When** the spec is moved from `reviewing` to `verifying`, a quick-lane spec from `implementing` to `verifying`, or any spec to `done`
- **Then** the move exits 1 and lists the open blocker IDs; after `specone findings waive <id> <finding>... --by <name> --type <type> --reason <text>` each named finding records the name, reason type, reason and date and no longer blocks; when a review was recorded for the spec (`specone findings add` also notes it in the spec's state file) but `review.sarif` is missing, each of these moves exits 1 with "review.sarif is missing; run the review again"; open major findings refuse the move to `done` with the forceable refusal `open_majors` until fixed or waived; and moves from `reviewing` back to `implementing` or `spec_review` are never refused because of findings

### CLI-FINDINGS-AC04: Generic secret assignments masked

- **Given** a finding whose `summary` or `evidence` holds an assignment such as `API_KEY = "<value>"`, `db_password: '<value>'` or `AUTH_TOKEN="<value>"`, where the name contains `key`, `secret`, `token` or `password` (any case) and the quoted value has 8 or more characters, or an unquoted assignment such as `PASSWORD=<value>` or `password: <value>` whose value runs to the end of the line or the next whitespace and has 8 or more characters
- **When** `specone findings add` or `specone audit --sarif` records it
- **Then** the value is replaced by `***` before anything is written and the name stays readable; a shorter value, or a name without those words, is left unchanged

### CLI-FINDINGS-AC05: Per-task review

- **Given** a spec whose plan task commits have a subject with the scope `(<ID>)` and a `Task: <N>` line (docs/spec-format.md)
- **When** `specone findings scope <id> --task <N> --json` runs, and a reviewer records `specone findings add <id> --lens <lens> --task <N>`
- **Then** the scope's `base` is the parent of the oldest commit of task N, `end` its newest commit, `base_from` is `task:<N>`, `changed_files` are that range's files without `review.sarif`, the files `specone init` writes and caches (as in CLI-WORKFLOW-AC08), the diff is written to `.specone/state/<id>.task-<N>.review.diff`, and `reuse` is false; with no such commit it exits 1, and `--task` with `--base` is a usage error (exit 2); `findings add --task` gives each new finding `task`, marks fixed only findings of the same lens and task, and keeps the end review's `last_review` fields unchanged, so the end review still covers the whole diff, adding only the task's commit to `last_review.task_reviews` (in git); a full-lane spec without a host plan with 2 or more code tasks is refused (forceable `task_review_missing`) when it leaves `implementing` while a finished code task other than the last (counting only code tasks with a task commit since the spec last entered `implementing`, TASK-REVIEW-SINCE) has no task review, or a task-review blocker or major is open

## Constraints and non-goals

- Findings never contain real secrets (D0019).
- Verifying findings with a second pass is Phase 2.
- `specone audit --sarif` (CLI-AUDIT-AC02) reuses the finding checks of AC01 and the SARIF mapping of AC02 for `/specone:security` reports.

## Glossary

- **SARIF:** Static Analysis Results Interchange Format, a standard JSON format for code-analysis results.
- **Blocker:** the most severe finding; the spec cannot move to `verifying` while one is open.

## Open questions

- [x] How is a blocker marked as fixed? Suggested answer: the next review run of the same lens no longer reports it, and `specone findings add` then marks it fixed. **Decided 2026-11-30:** the suggested answer is accepted (the next run of the same lens no longer reports it, and `specone findings add` marks it fixed).

## History

- 2026-11-30: Open question resolved with the suggested answer.
- 2026-11-30: Split out of SKILL-REVIEW (old AC02, AC03, AC04) to keep each spec at 7 ACs or fewer.
- 2026-11-30: Revised after product-owner review (findings [7], [28], [29]).
- 2026-11-30: Fixed cross-spec issues and trimmed (4 to 3 ACs: the waiver merged into the blocker guard AC03; the decided "marked fixed" rule added to AC01).
- 2026-11-30: Final consistency pass (noted that CLI-AUDIT reuses the finding format and SARIF mapping).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-4-review-followups.md items 14 and 16): AC01 masks secret values in findings; AC03 also refuses a move to `done` with open blockers.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-6-followups.md items 19 and 32): AC03 refuses the moves when a recorded review's `review.sarif` is missing; new AC04 masks generic secret assignments.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-7-followups.md item 19): AC04 also masks unquoted values of 8 or more characters.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS section C6)): new AC05 per-task review scope and findings.
- 2026-12-02: Prose only, no AC text changed (owner plan 2026-12-02 (PROGRESS section B.3)): names the build flow of `/specone:spec` and `/specone:security` instead of the removed `/specone:build` and the old `/specone:secure`.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS section D1, recheck round 2 B3): AC05 also leaves caches out of a task's `changed_files`.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS section C.3, recheck round 2): AC01 refuses a finding whose file does not exist (neither in the working tree nor in git) or whose line is past the end of the file.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS sections C.3, C.5 and C.6, recheck round 3): AC01 a folder or a file only on another branch is not a real file; AC03 open majors refuse done (forceable); AC05 task reviews are recorded in `last_review.task_reviews` and checked when leaving `implementing`.
- 2026-12-06: Renamed the state `po_review` to `spec_review` and the metrics kind `po_finding` to `spec_finding` (owner decision D0048), name only.
- 2026-12-07: Amended by PROOF-INPUTS (D0051 item 3): `.specone/config.toml` counts in review scopes, also per task (AC05), with secret values masked in its diff.
- 2026-12-07: Amended by FINDINGS-CLOSE (D0051 item 2): CLI-FINDINGS-AC01: an unreported finding is marked fixed only when its code changed since it was last reported; each closure records `fixed_by`.
- 2026-12-07: Changed by TASK-REVIEW-SINCE (owner-approved, project review A11): AC05's task-review guard counts only code tasks with a task commit since the spec last entered `implementing` (not from `blocked`).
- 2026-12-07: Changed by HARDENING (owner-approved): a rename or copy touching a secret file lists both paths in `secret_files` and diffs neither; `last_review` stores `ac_sha256`. No AC changed.
- 2026-12-13: Amended by FIX-BATCH: an unknown `--lens` is a usage error
  (exit 2, `unknown_lens`), checked before any finding is read.
- 2026-12-21: Changed by HUMAN-COMMANDS-AC01 (D0056 item 1): `--by` of `findings waive` and `findings accept` is optional; missing or blank, it is the trimmed `git config user.name`, and with no usable git name the command exits 2. The hints the CLI prints have no `--by`. AC text unchanged.
- 2026-12-22: Amended by FLOW-SHIP-AC04: AC02 a `fixed` finding is written to SARIF with `kind` `pass` and `level` `none`. AC text unchanged.
- 2026-12-22: Amended by REVIEW-REUSE: AC05's `reuse` is also true when no file changed since the last end review is under the spec's `code` or `tests` or in its folder (besides its done files), and false with `--base` (owner approval of REVIEW-REUSE, D0034). AC text unchanged.
- 2026-12-23: JSON-CONTRACT (draft): AC05's `last_review.task_reviews` is added to `findings-scope-1`, and `findings add` writes no file when it exits 1 because `state.json` cannot be read. AC text unchanged.
- 2026-12-23: Amended by DRIFT-CHECK-AC02: CLI-FINDINGS-AC01: a finding may carry `drift_ac` (an AC of another spec; lens spec-compliance, severity minor or nit). Applies only through `specone amend` after the owner approves DRIFT-CHECK. AC text unchanged.
- 2026-12-23: Amended by FIX-FIRST-AC01/AC02: CLI-FINDINGS-AC01: an input item may carry `"fixed": true` with `same_as`; findings store `seen_commit` and `fix_claim`. Applies only through `specone amend` after the owner approves FIX-FIRST. AC text unchanged.
- 2026-12-23: Changed by DRIFT-CHECK-AC02: CLI-FINDINGS-AC01 text now says a finding may carry `drift_ac` (another spec's AC; lens spec-compliance, severity minor or nit).
- 2026-12-23: Changed by FIX-FIRST-AC01/AC02: CLI-FINDINGS-AC01 text now names the input field `fixed` and the stored fields `seen_commit` and `fix_claim`.
- 2026-12-23: CLI-FINDINGS-AC03 amended: WAIVE-ONE: findings accept removed; waive takes a reason type; waive takes several findings
- 2026-12-23: CLI-FINDINGS-AC01 updated to today's behavior before baseline approval: an unreported finding is marked fixed (with `fixed_by`) only when its code changed, else kept open (FINDINGS-CLOSE).
- 2026-12-23: CLI-FINDINGS-AC02 updated to today's behavior before baseline approval: a `fixed` finding is written with `kind` `pass` and `level` `none` (FLOW-SHIP-AC04).
- 2026-12-23: CLI-FINDINGS-AC05 updated to today's behavior before baseline approval: the task-review guard counts only code tasks with a task commit since the spec last entered `implementing` (TASK-REVIEW-SINCE).
