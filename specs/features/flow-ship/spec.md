---
id: FLOW-SHIP
title: From approval to an open PR without extra steps
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [OWNER-COMMANDS, SCHEDULED-AUDIT, CLI-FINDINGS, SKILL-SPEC]
last_reviewed: 2026-12-24
---

# From approval to an open PR without extra steps

## Purpose

After approval the user types the build command again, and after done they push and open the PR by hand. A project also has no ready CI check that its specs are tested, and fixed findings still show as errors in SARIF reports. This spec removes those steps and gaps; the user still decides every push.

## Requirements

- When the owner approves a spec in Claude Code, the system shall continue its build without a new command.
- When a spec reaches done, the system shall offer to push its branch and open the PR, and do it only on the user's yes.
- When the user asks for it, the system shall add a pull request check workflow that runs `specone validate --require-tests`.
- When a finding is fixed, the system shall not report it as an error in SARIF.

## Glossary

- **PR check workflow**: `.github/workflows/specone-check.yml`, written by `specone init --pr-check`; its first line is `# written by specone <version>`.
- **`pr.md`**: the PR text the done step writes; its first line is the PR title, the rest is the description.
- **`gh`**: GitHub's command line tool.
- **SARIF**: the standard JSON format for code-scanning results; each result has a `kind` (`fail` or `pass`) and a `level` (`error`, `warning`, `note` or `none`).

## Acceptance criteria

### FLOW-SHIP-AC01: The build goes on after approval

- **Given** `/specone:approve` in Claude Code
- **When** the approval succeeds, the words named no `--pr`, and the next step is `/specone:spec <ID>` for the ID just approved
- **Then** the approve skill continues the build of that spec in the same reply: it loads the fix skill when the spec's change type is `fix` (the fix skill resumes at its reproduce step: one test for the fix AC from the bug, and the evidence request when the bug does not reproduce), else the spec skill
- **And** on a refusal (the `refused (exit <N>)` line of FLOW-TRIM-AC01), with `--pr`, or with any other next step, it ends with the `Next:` line as before; `waive` is unchanged

### FLOW-SHIP-AC02: Push and PR on the user's yes

- **Given** `specone pr <ID>` (new command) for a spec in `done`
- **When** it runs
- **Then** it refuses (exit 1, nothing pushed) outside a git repository, when the spec's `pr.md` cannot be read, or when the current branch is not the spec's branch from `specone branch <ID>` or is the main branch; else it runs `git push -u origin <branch>` and `gh pr create --base <main branch> --title <first line of pr.md> --body-file <the rest>` as argument lists (no shell), never with `--force`, and prints the PR link
- **And** when a PR for the branch exists it prints that link and creates none; without `gh`, without `origin`, or when a command fails, it prints the error as it is and the commands to run by hand, and exits 1
- **And** the spec and fix skills, when a spec reached `done` in the run, ask "Push `<branch>` and open a PR?" with `yes` as the recommended answer (CLEAR-QUESTIONS) and run `specone pr <ID>` only on yes; no skill pushes or opens a PR without that yes in the same run

### FLOW-SHIP-AC03: An optional pull request check

- **Given** `specone init --pr-check`
- **When** it runs
- **Then** it writes the PR check workflow, listed in its planned files, also with `--dry-run` (which writes nothing)
- **And** the workflow runs on `pull_request` and `workflow_dispatch` only, with `permissions` `contents: read` only, `concurrency` per ref, and a timeout; every `uses:` is pinned to a full commit SHA; checkout takes the PR head commit with full history (`fetch-depth: 0`) and `persist-credentials: false`; specone is installed from the `v<version>` tag as in SCHEDULED-AUDIT-AC02; no `${{ }}` is inside a `run:` script; one step runs `specone validate --require-tests` and the job fails when it fails
- **And** an existing file is kept with the warnings `pr_check_workflow_exists` or `pr_check_workflow_outdated`, as in SCHEDULED-AUDIT-AC01; `--no-pr-check` writes `[ci] pr_check = false`; both flags together exit 2; `specone init` without them never writes or changes the file
- **And** the init skill asks "Add a pull request check that runs specone validate in GitHub Actions?" with `yes` as the recommended answer (CLEAR-QUESTIONS) in the same batch as the weekly check question, under the same conditions (so not in the automatic first-run setup) with its own key and file; init's `commit` command lists the file when written

### FLOW-SHIP-AC04: Fixed findings are not errors in SARIF

- **Given** a finding with status `fixed`: in `review.sarif`, or a code finding with `"status": "fixed"` in the `specone audit --sarif` input (the only other accepted value is `open`, the default)
- **When** the SARIF file is written
- **Then** its result has `kind` `pass`, `level` `none` and `properties.status` `fixed`; open, waived and accepted findings are written as before
- **And** the security skill passes `"status": "fixed"` for a code finding fixed in the run

## Constraints and non-goals

- No new dependency; `gh` is optional.
- Git and `gh` run from the CLI with argument lists, never through a shell; the owner still runs every owner command; pushing needs the user's yes.
- Amends OWNER-COMMANDS-AC02 (approve continues the build), SKILL-DONE and SKILL-SPEC (the spec and fix skills, never the done step, may push and open the PR after the user's yes) and CLI-FINDINGS-AC02 (fixed findings); each gets a History line.
- Non-goal: merging the PR.

## History

- 2026-12-22: Created from the v0.31 flow audit (owner: all flow changes in v0.31).

- 2026-12-22: Spec review applied: push and PR through `specone pr` with argument lists, branch checks and error cases; approve continues only for the approved ID without --pr; PR check history, concurrency and flags; explicit fixed status; amendments named.
- 2026-12-22: AC03 amended with SCHEDULED-AUDIT-AC04: no CI question in the automatic first-run setup.
- 2026-12-22: FLOW-SHIP-AC02 amended: verify spec sync: the AC now names behavior the code already has (owner, v0.31)
- 2026-12-22: Done (full lane); change note changes/2026-12-22-flow-ship.md.
- 2026-12-22: Changed by CLEAR-QUESTIONS (owner decision 2026-12-22): AC02 and AC03 questions end with the recommended answer `yes` in the CLEAR-QUESTIONS form, not `Suggested: yes`.
- 2026-12-22: FLOW-SHIP-AC02, FLOW-SHIP-AC03 amended: Owner decision 2026-12-22: CLEAR-QUESTIONS: questions end with recommended yes, not Suggested: yes
- 2026-12-23: Amended (owner decision 2026-12-23): AC01 continues a fix spec with the fix skill, so the reproduce step is not skipped.
- 2026-12-23: FLOW-SHIP-AC01 amended: owner decision 2026-12-23: after approve, a fix spec continues with the fix skill
- 2026-12-23: FLOW-SHIP-AC01 amended: WAIVE-ONE: the accept skill is removed
- 2026-12-23: FLOW-SHIP-AC01 amended: WAIVE-ONE (2026-12-23): accept removed; waive takes --type and several findings; help lists commands only
- 2026-12-24: Done (full lane); change note changes/2026-12-24-flow-ship.md.
