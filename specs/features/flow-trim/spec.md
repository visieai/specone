---
id: FLOW-TRIM
title: Fewer steps from setup to a shipped PR
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [OWNER-COMMANDS, CLI-INIT, SKILL-SPEC, SKILL-FIX]
last_reviewed: 2026-12-24
---

# Fewer steps from setup to a shipped PR

## Purpose

A user goes from setup to a merged PR with as few actions as possible, and every step they see is clear. Today a refused owner command shows a raw failure, setup files are never committed, the owner confirms approval twice, verify repeats test and review work that nothing changed since, and done can end up `done` with uncommitted files.

## Requirements

- When an owner command is refused inside a skill, the system shall show the reason and the next step.
- When setup writes files, the system shall give the one command that commits them.
- When a spec waits for approval, the system shall ask the owner for it once.
- When nothing changed since the green run or the last review, the system shall not run that work again in verify.
- When the done step cannot commit, the system shall keep the spec in `verifying`.

## Glossary

- **Owner command**: `/specone:approve` or `/specone:waive`, which run `specone owner` (`/specone:accept` was removed by WAIVE-ONE).
- **Refusal**: a non-zero result of `specone owner` (usage error, guard refusal or other error).
- **Proven run**: a passing recorded run of the same command at the current commit, with no uncommitted feature files and no later failed run (DONE-LEAN-AC02 rules).
- **Green run**: the recorded passing test run after the code is written.
- **End review**: the last recorded review of the whole change, made in `reviewing` (it has a `commit`).
- **Spec sync**: verify's check that the final diff and the ACs agree.
- **Done step**: the last build step; it writes the change note, PR text and knowledge, then moves the spec to `done`.

## Acceptance criteria

### FLOW-TRIM-AC01: A refused owner command is shown cleanly

- **Given** `specone owner <action> --exit-zero`
- **When** the result is a refusal
- **Then** the text output is the same error text, then the line `refused (exit <N>)` with the code it would have exited with, then the next step as `specone next` gives it
- **And** with `--json` the payload is the same as without `--exit-zero`, plus `exit_code` N (and `ok` false)
- **And** it exits 0; `--exit-zero` is applied by this CLI after any hand-over to the project launcher and is never passed to it; without `--exit-zero` exit codes are as before
- **And** the `approve` and `waive` skills pass `--exit-zero` and show the error, the refused line and one `Next:` line

### FLOW-TRIM-AC02: Setup gives the commit command

- **Given** `specone init`
- **When** it runs
- **Then** its `--json` payload has `commit`: the `git add ...` command its text output prints; `commit` is null with `--dry-run` and outside a git work tree
- **And** the init skill ends its setup reply with that command for the user to run, and commits nothing itself

### FLOW-TRIM-AC03: The owner approves once

- **Given** a spec in `spec_review` with no open question, on the self route (`[reviewers] spec = "self"`)
- **When** the spec or fix skill asks for approval
- **Then** it shows the ACs and one `Next:` line with the approve step, and asks no separate "Approve?" question
- **And** in Claude Code the build goes on through FLOW-SHIP-AC01; in other tools it goes on at the owner's next message when `specone state get` shows `approved`; the developer route is unchanged

### FLOW-TRIM-AC04: Verify reuses a proven test run

- **Given** verify of a spec whose app sets no `check`
- **When** it runs `specone testrun <ID> --phase verify --skip-proven` for the test command (the spec's `test`, else the app's `test`)
- **Then** a proven run of that command counts as a pass without running again (`"skipped": "proven"`); with no proven run it runs as before; lint and typecheck run as before
- **And** the verify skill passes `--skip-proven` for that test command

### FLOW-TRIM-AC05: Verify reuses the end review

- **Given** verify after an end review
- **When** `specone findings scope <ID> --json` reports `reuse` true, that review's base is the merge base with the main branch, and it has no open spec-compliance finding
- **Then** verify skips its spec sync and says so in one line; otherwise it runs the sync as before

### FLOW-TRIM-AC06: Done commits before it moves

- **Given** the done step after it wrote its files
- **When** it commits
- **Then** it commits them while the spec is still `verifying` ("nothing to commit" is not a failure), then moves the spec to `done`, then adds the state files to that commit with `git commit --amend --no-edit` only when HEAD is the commit this step made, else in a new commit
- **And** when the first commit fails, the spec stays in `verifying` and the step shows the error and stops with status `refused`; when the amend or the new commit fails, it shows the error and the exact `git add` and `git commit` lines to run, and stops with status `refused`

## Constraints and non-goals

- No new dependency.
- The owner still runs every owner command; no skill approves, waives or accepts.
- Amends OWNER-COMMANDS-AC02 (owner skills pass `--exit-zero`), SKILL-SPEC-REVIEW-AC02 (no separate approval question), DONE-LEAN Constraints and SKILL-VERIFY-AC01 (proven test run without `check`), SKILL-VERIFY-AC02 (sync reuse) and SKILL-DONE (commit before the move); each of those specs gets a History line.
- Non-goal: changes to the red and green runs or to the review lenses.

## History

- 2026-12-22: Created from the v0.31 flow audit (owner: fix refused owner output, show the commit line, approve once, all flow changes in v0.31).

- 2026-12-22: Spec review applied: refusal defined, launcher hand-over, JSON exit_code, commit null cases, self route only, CLI skip-proven without check, end review base, done rerun and amend cases, amendments named.
- 2026-12-22: Done (full lane); change note changes/2026-12-22-flow-trim.md.
- 2026-12-22: Changed by OWNER-NEXT (OWNER-NEXT-AC01): the `Next:` line after a refusal (FLOW-TRIM-AC01) is now the next step of the spec the owner step acted on, in the plugin form. AC text unchanged.
- 2026-12-22: Amended by VERIFY-ONCE: AC04 `--skip-proven` works for any command, not only `test` (owner approval of VERIFY-ONCE, D0034). AC text unchanged.
- 2026-12-22: Amended by EARLY-SYNC-AC04: AC05's skip rule is replaced by `sync_reuse`, the only skip rule. AC text unchanged.
- 2026-12-23: FLOW-TRIM-AC01 amended: WAIVE-ONE: the accept skill is removed
- 2026-12-23: FLOW-TRIM-AC01 amended: WAIVE-ONE (2026-12-23): accept removed; waive takes --type and several findings; help lists commands only
- 2026-12-24: Done (full lane); change note changes/2026-12-24-flow-trim.md.
