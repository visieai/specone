---
id: CLI-WORKFLOW
title: Workflow commands: new, lane, testrun, guards, status
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/workflow.py, plugin/cli/src/specone/status.py]
tests: [plugin/cli/tests/test_workflow.py]
depends_on: [CLI-STATE, CLI-APPROVE, CLI-TRACE, CLI-FINDINGS]
last_reviewed: 2026-12-25
---

# Workflow commands: new, lane, testrun, guards, status

## Purpose

specone's skills are the AI steps (write a spec, plan, implement and so on). They need a few small CLI commands that always behave the same way. These commands create a spec, choose its lane, run the tests and record the result, and show the status of all specs. This spec also holds three guards. A guard is a rule that refuses a state change: no coding without a plan, no leaving implementation without a failing test first, and no `done` while an AC has no test. Because the CLI checks these rules, the AI cannot skip them.

## Users and scenarios

- The spec skill creates a new spec with `specone new`.
- The spec skill puts a one-line fix in the quick lane with `specone lane <id> quick`.
- The implement step records a failing ("red") test run, then a passing ("green") one.
- The verify step records the lint and type-check runs, or the app's `check` run (VERIFY-CHECK).
- The user runs `/specone:status` to see what is waiting for them.

## Requirements

- When a spec is created, the system shall create it from the template with state `draft` and lane `full`.
- When the quick lane is requested, the system shall allow it only within the `[quick]` limits.
- When the full lane is requested before `done`, the system shall allow it, and return the spec to `approved` if planning was skipped.
- When a test run is recorded, the system shall store its result with enough detail to check it later.
- When a spec leaves `implementing`, the system shall require a red run followed by a green run.
- When status is requested, the system shall show for each spec what it needs next.

## Acceptance criteria

### CLI-WORKFLOW-AC01: Create a spec

- **Given** a new spec ID that follows D0010 and a title
- **When** `specone new <ID> --title <title>` runs
- **Then** `specs/features/<id-lower>/spec.md` is created from the template, with `owner` taken from `git config user.name` when it is set, else the OS user name, and a state file in `draft`, lane `full`; an ID that breaks D0010 or already exists is refused and no file is written, with an existing ID error suggesting `specone next <ID>` or another ID; and a title over 200 characters after trimming, or with a control character, is a usage error (exit 2) and no file is written (STATE-SIZE-AC02, STATE-SIZE-AC03)

### CLI-WORKFLOW-AC02: Choose the lane

- **Given** a spec before `implementing` (for `quick`) or before `done` (for `full`)
- **When** `specone lane <id> quick` or `specone lane <id> full` runs
- **Then** `quick` succeeds only if the ACs added or changed since the last approval (compared with the per-AC hashes from CLI-APPROVE-AC01, or, after a move to `spec_review` cleared the approval, with its `previous_ac_hashes` (CLI-APPROVE-AC02); all ACs for a spec never approved) are at most `quick.max_acs` and the `app` field names at most `quick.max_apps` apps, and the larger of `--estimated-files <n>` (when given) and the number of files the spec's branch already changed (counted as in AC08) is at most `quick.max_files`; otherwise it exits 1 and names each exceeded limit; every lane change is recorded in the history; and `full` always succeeds, and for a spec in `implementing` or `verifying` it also moves the spec back to `approved`, logged as rework with the note `lane switch`

### CLI-WORKFLOW-AC03: Plan and done guards

- **Given** a full-lane spec moving to `planned` or `implementing`, and any spec in `verifying` moving to `done`
- **When** the move is requested
- **Then** the move to `planned` or `implementing` is refused unless `design.md` exists and its Tasks section mentions every AC ID, and the refusal lists the missing AC IDs; and the move to `done` is refused unless `specone validate <id> --require-tests` reports no errors for that spec, the spec has no open blocker findings (CLI-FINDINGS-AC03), the knowledge step is recorded (CLI-KNOWLEDGE-AC03), a test command is configured (the spec's front matter `test`, the app's `test`, or the app's `check`; with none the move is refused, `done_test_missing`), since the spec last entered `verifying` a `verify` run of a configured test command (the spec's front matter `test` or the app's `test`) passed at the current HEAD commit, a `verify` run of the app's `lint` and `typecheck` (when set) passed, and the last `verify` run of each command passed, (for an app that sets `check`, a `verify` run of `check` that passed at the current HEAD commit, with the last run of `check` and of the spec's front matter `test` (when set) passing, replaces these three requirements and other verify runs are ignored, VERIFY-CHECK-AC03) and `review.sarif` records a `last_review` at the current HEAD commit with both end-review lenses, `spec-compliance` and `security`, recorded at that commit (`last_review.lenses`; outside git, both lenses recorded); a run or review whose commit differs from HEAD only by files that are not feature files (CLI-WORKFLOW-AC08: specone's own files and caches) or `review.sarif`, with `spec.md` unchanged, counts as at HEAD; a verify run or end review counts only when it was recorded with no uncommitted changes to feature files (CLI-WORKFLOW-AC08), and the move to `done` is refused while feature files have uncommitted changes; the refusal names each missing item

### CLI-WORKFLOW-AC04: Record a test run

- **Given** a spec whose front matter sets `test: "<command>"`, or whose app has `test` configured in `[[apps]]`, or a command given with `--cmd`
- **When** `specone testrun <id> --phase red|green|verify [--cmd <command>] [--timeout <seconds>]` runs
- **Then** the command (`--cmd`, else the spec's `test`, else the app's `test`; for red and green with no `--cmd` and no spec `test`, the app's `test` narrowed to the spec's own test files when it is a known runner, RUN-SCOPE-AC01) runs in the app's path (for an app with `clean_run = true`, a verify run, and a green run with `--skip-proven`, run in the app's folder inside a clean checkout of HEAD, CLEAN-RUN-AC01), and a run is added to the state (old runs no guard needs are trimmed in the same write, STATE-SIZE-AC04) with `phase`, `command`, `exit_code`, `commit` (null outside git), `dirty`, `duration_s`, `started_at` (UTC ISO 8601) the last 4,000 characters of output, `collection_error` and, for a narrowed run, `scope: "spec"`, and, for a run in a clean checkout, `checkout: "clean"`, with secret values in the command and the output masked as `***` (CLI-FINDINGS-AC01 patterns; the state file is committed); a failing run stopped at collection or import (pytest exit 2 to 5, or output with `ERROR collecting`, `errors during collection`, `Failed to import test module`, `Cannot find module`, `ERR_MODULE_NOT_FOUND` or `Test suite failed to run`, or a test file that does not compile: a unittest `loadTestsFromName` traceback, or a node `wrapSafe` or `compileSourceTextModule` frame) has `collection_error` true and never matches as red; a run whose command could not start (exit 126 or 127, or shell output such as `command not found` or `cd: ...: No such file or directory`, or make's missing-target error: `No rule to make target` from GNU make or gmake, `don't know how to make` from BSD make or nmake) never matches as red or green; the exit code is 0 when the result matches the phase (red fails, green and verify pass) and 1 otherwise; with no test command and no `--cmd` it exits 2 naming the missing `[[apps]].test`; and a run longer than the timeout (default 900 seconds) is stopped, recorded as `timed_out`, and exits 1

### CLI-WORKFLOW-AC05: Red before green

- **Given** a spec in `implementing`
- **When** it is moved to `reviewing` or `verifying`
- **Then** the move is refused unless, since the spec last entered `implementing`, a failing red run was recorded and a later green run passed with the same command as that red run, a configured test command (the spec's front matter `test` or the app's `test`) or `scope: "spec"` (RUN-SCOPE-AC02); when a test command is configured, a red run counts only when it used one of them or has `scope: "spec"`; `verify` runs do not count as red or green

### CLI-WORKFLOW-AC06: Status

- **Given** a project with specs in different states
- **When** `specone status --json` runs
- **Then** it prints `specone.status/1` with, per spec: `id`, `title`, `status`, `state`, `lane`, `acs`, `tested_acs`, `open_questions` (count of `- [ ]` lines under Open questions), `tasks_done` (count of `- [x]` lines under Tasks in `design.md`), `tasks_total` (count of `- [x]` and `- [ ]` lines there; both null without `design.md`), `waiting_for` and `adopted`; an approved spec has `waiting_for` `build`, matching `next`'s `start build` action; a generated spec (`generated: specone adopt`, ADOPT-AC04) has `adopted` true and `waiting_for` `none`, and the text output marks it adopted with its host tool instead of a pipeline step; the text output shows each other spec's workflow `state` next to its front-matter `status`; and with no specs, `specs` is empty and the exit code is 0; `warnings` lists one `spec_unreadable` warning per spec it cannot show (no `id`, an invalid `id`, unreadable, not UTF-8 or over 1 MB) and one `spec_id_duplicate` warning per ID two specs share, and is left out when there is none (INPUT-ROBUST-AC02)

### CLI-WORKFLOW-AC07: Size check in the lane result

- **Given** a spec with more ACs than `size.max_acs` or more apps in its `app` field than `size.max_apps` (`[size]` in config)
- **When** `specone lane <id> quick|full --json` runs, with or without `--estimated-files <n>`
- **Then** the `specone.lane/1` output has `exceeded_size`, a list of `{limit, max, actual}` for each exceeded `[size]` limit (`size.max_acs`, `size.max_apps`, and `size.max_estimated_files` only when `--estimated-files` is given), empty when none is exceeded; the size check never refuses the lane and never changes the exit code

### CLI-WORKFLOW-AC08: Quick-lane check with the changed files

- **Given** a spec on its branch (AC09) with files changed since the merge base with the main branch, and the `[quick]` limits `max_acs`, `max_apps` and `max_files`
- **When** `specone lane <id> quick --check --json` runs
- **Then** the lane and the state do not change; the `specone.lane/1` output lists each quick-lane limit with its max and actual value, counting changed files from the branch diff without the files `specone init` writes (`.specone/**`, `AGENTS.md` and the placed `specone-*` skill folders), caches and installed packages (`__pycache__`, `*.pyc`, `.pytest_cache`, `node_modules` and the like) and the spec's own folder; outside git or with no merge base, `max_files` has actual null and is not checked; and the exit code is 1 when a limit is exceeded, else 0

### CLI-WORKFLOW-AC09: The spec's branch

- **Given** a spec in a git repository
- **When** `specone branch <id> --json` runs
- **Then** the work moves to the spec's branch: `fix/<id-lower>` when the spec's state history since its last `done` has a note starting with `fix:`, else `feat/<id-lower>`; an existing branch of that kind is reused, else an older `specone/<id-lower>` branch of that spec; `action` is `stay` (already on it), `create`, `switch`, or `reset` (an existing branch already merged into the current commit restarts from it); uncommitted changes come along untouched and are listed as `spec_paths` (the spec's own folder) and `user_paths`; `--dry-run` changes nothing; outside git it exits 1

### CLI-WORKFLOW-AC10: The timeout stops the whole run in real time

- **Given** a `specone testrun` command whose child starts a grandchild that ignores the child's exit (it keeps running, keeps the output open, or moves to its own session or process group)
- **When** the run lasts longer than `--timeout <seconds>`
- **Then** specone stops the child, its process group and every process the run started that is still alive at that moment, and returns within the timeout plus a grace of at most 10 seconds; the run is recorded as `timed_out` with `duration_s` the real elapsed time; no process from the run is left alive (POSIX: the process group and the processes it started; Windows: the process tree); and the timeout and `duration_s` count real elapsed time, including time the computer was asleep, so a run that starts before a sleep is stopped once the timeout has passed after the computer wakes

## Constraints and non-goals

- `testrun` never installs anything. It runs only the configured command or the one given with `--cmd`.
- The command runs with one extra environment variable, `SPECONE_TESTRUN_<hex>=1` (a random name for each run), so that on macOS and Linux a timeout also finds processes of the run that left its process tree (AC10). Test code can see it and should not use it.
- The CLI checks the AC and app limits of the quick lane, and with `--check` also the changed-file count (AC08). The new-dependency limit (D0017) is checked by the skills, which then run `specone lane <id> full`.
- `waiting_for` is one value, the first that applies in this order: `blocked_question` (state `blocked`), `developer_review` (state `spec_review` and `review-request.md` exists), `approval` (state `spec_review`), `open_blockers` (the spec has open blocker findings in `review.sarif`, CLI-FINDINGS-AC03), `build` (state `approved`), `none`. Open blockers count as zero while that file does not exist.
- A review fix that changes no behavior cannot get a failing test first. It leaves `implementing` through the forced override (CLI-APPROVE-AC04) with a note naming the finding, as SKILL-REVIEW-AC04 describes. A verify fix that changes no behavior does the same (SKILL-VERIFY-AC03).
- A red run that failed at collection or import, or whose test file does not compile, never counts (AC04). Other wrong reasons, such as an error thrown inside one test, are left to the implement skill.
- Non-goal: metrics trends (Phase 3).

## Glossary

- **Lane**: `full` (default) or `quick` for small changes (D0017). The quick lane skips the spec-reviewer agent and the plan.
- **Red run**: a test run recorded before the code exists. It must fail, which proves the test checks something new.
- **Green run**: a test run recorded after the code is written. It must pass.
- **Verify run**: a check run during verify (tests, lint, type check, or the app's `check` command, VERIFY-CHECK). It is recorded but is not part of the red-then-green rule.
- **Dirty**: when the run or review was recorded, feature files (CLI-WORKFLOW-AC08) had uncommitted changes, or the dirty state could not be read.
- **Guard**: a rule that refuses a state change.

## Open questions

## History

- 2026-11-30: Created in Step 0.4.
- 2026-11-30: Revised after product-owner review (findings [5], [6], [15], [16], [38], [54]).
- 2026-11-30: Fixed cross-spec issues and trimmed (7 to 6 ACs: plan guard and done guard merged into AC03; status renumbered AC07 to AC06; waived findings now come from CLI-FINDINGS; forced-override note cites SKILL-REVIEW-AC06).
- 2026-11-30: Final consistency pass (`waiting_for` uses `open_blockers` instead of `waived_findings`, to match CLI-CONTEXT-AC03; review and verify notes cite SKILL-REVIEW-AC04 and SKILL-VERIFY-AC03; `integrating` removed from AC05 and marked Phase 2).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-4-review-followups.md items 13, 14, 15 and 28): AC01 owner from `git config user.name`; AC02 compares with `previous_ac_hashes`; AC03 done guard refuses open blockers; AC05 green run uses the red run's command or the configured `test`.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-5-followups.md item 1): new AC07 size check in `specone.lane/1` (`exceeded_size`, `--estimated-files`).
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-cli-workflow-integrating-line.md (single item)): removed the `integrating` line from Constraints (D0031 item 3).
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-6-followups.md items 15, 21, 29 and 31): AC03 done guard also needs a passing `verify` run of the configured test and a `last_review` at HEAD; AC05 a red run counts only with the configured `test` when one is set; AC06 `adopted` in status; new AC08 `specone lane <id> quick --check` counts changed files; Constraints line updated.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-7-followups.md items 11 and 16): AC02 checks `--estimated-files` against `quick.max_files`; AC06 text shows the workflow state next to `status`.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS sections D1 and C4)): AC04 runs the spec's front matter `test` before the app's `test` and records `collection_error`, and a red run that failed at collection or import never matches; AC05 and AC03 accept runs of the spec's `test`; AC03 also needs the knowledge step; AC08 leaves out the files `specone init` writes; Constraints line on wrong-reason red runs updated.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS section D1, recheck round 2 B2): AC04 also marks a test file that does not compile (unittest by name, node CommonJS and ES modules) as `collection_error`.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS section D1, recheck round 2 B3): AC08 also leaves out caches and installed packages, so a test run never fills the quick-lane file count.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS section C.6, recheck round 2): AC03 done needs both end-review lenses at HEAD, not any one review; `findings add` stores each lens's commit in `last_review.lenses`.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS sections C.6, C.7 and D.3, recheck round 3): AC03 done needs the test run at HEAD, the configured lint and typecheck runs and the last run of each verify command passing, and a commit of only runtime files keeps a review or verify run at HEAD; AC04 masks secret values in the recorded command and output; AC01 the template AC heading of a dotted ID uses its root ID (D0010).
- 2026-12-04: AC01 existing-ID errors suggest `specone next <ID>` or another ID (accepted follow-up item 6).
- 2026-12-04: AC06 reports `waiting_for` `build` for approved specs, matching the `specone next` action (accepted follow-up item 4).
- 2026-12-05: Renamed by owner decision D0046: the `product-owner` agent is now `spec-reviewer` (name only; the state `po_review` and `--po-finding` stay).
- 2026-12-06: Renamed the state `po_review` to `spec_review` and the metrics kind `po_finding` to `spec_finding` (owner decision D0048), name only.
- 2026-12-06: Changed by owner approval (v0.8.0 plan: "yes add them, do v0.8"): new AC09 `specone branch`, build branches named `feat/<id-lower>` or `fix/<id-lower>`; AC08 names the spec's branch from AC09.
- 2026-12-06: Changed for D0050 item 5 (owner approval with VERIFY-CHECK): AC03 for an app with a `check` command, a passing verify run of `check` at HEAD replaces the test, lint and typecheck verify runs (VERIFY-CHECK-AC03).
- 2026-12-06: Fixed by owner approval (project review, group A: A2, A6, A9, A10): AC02 quick counts the branch's changed files and records lane changes; AC03 done needs a configured test command and counts only verify runs and reviews made with no uncommitted feature files; AC04 a command that could not start never matches.
- 2026-12-06: Glossary only, no AC text changed (CLI-WORKFLOW review F6, F14): Dirty means uncommitted feature files (AC03); when the state cannot be read it counts as dirty, the safe reading of AC03 (accepted review finding F14).
- 2026-12-06: Done (full lane); change note changes/2026-12-06-cli-workflow.md.
- 2026-12-07: Amended by PROOF-INPUTS (D0051 item 3): `.specone/config.toml` counts as a feature file for done and for runs at HEAD (AC03), but not for the quick-lane count (AC08).
- 2026-12-07: Changed by HARDENING (owner-approved): AC03's review at HEAD compares the AC and test-field hash, so the done step's own edits keep it current; AC08's quick-lane count reads the spec's branch by ref when another branch is checked out; runs list ignored test-loader files.
- 2026-12-12: Changed by RUN-HASH (owner-approved): AC04 a run also records `command_sha256`, the SHA-256 of the raw command; AC03 and AC05 match runs to commands, and group runs per command, by that hash, and by masked text only for runs recorded before it.
- 2026-12-13: CLI-HARDENING-AC08 masks local paths in the stored `command` and `output_tail` (`<project>`, `~`); AC text unchanged.
- 2026-12-20: CLI-WORKFLOW-AC04 amended by FIX-BATCH-FOUR-AC04 (owner approval of FIX-BATCH-FOUR, D0034).
- 2026-12-20: CLI-WORKFLOW-AC09 amended by FIX-BATCH-FOUR-AC06 (owner approval of FIX-BATCH-FOUR, D0034).
- 2026-12-22: Amended by DONE-SHARED-FILES: AC03's "counts as at HEAD" also allows commits of only shared batch files, and the at-HEAD diff turns off rename detection (owner approval of DONE-SHARED-FILES, D0034). AC text unchanged.
- 2026-12-22: Amended by REVIEW-REUSE: AC03's "counts as at HEAD" for the end review also allows changes outside the spec's `code`, `tests` and folder, per lens, by the rule `findings scope` reuses by (owner approval of REVIEW-REUSE, D0034). AC text unchanged.
- 2026-12-22: Changed by DONE-SHARED-FILES (owner decision 2026-12-22): CLI-WORKFLOW-AC03: shared batch files (no longer `docs/PROGRESS.md`) count for the verify run only; the review follows REVIEW-REUSE-AC03. AC text unchanged.
- 2026-12-23: STATE-SIZE (draft) refuses titles over 200 characters or with control characters (AC01) and trims old test runs when one is added (AC04); the AC text here changes only through `specone amend` and the owner's approval once STATE-SIZE is approved.
- 2026-12-23: To be amended by INPUT-ROBUST (owner 2026-12-23, every fix in v0.32): AC06 `specone.status/1` gets `warnings` for specs it cannot show and for duplicate IDs.
- 2026-12-23: CLI-WORKFLOW-AC01, CLI-WORKFLOW-AC04 amended: STATE-SIZE: text and title limits, run trimming, size refusal
- 2026-12-23: CLI-WORKFLOW-AC06 amended by INPUT-ROBUST-AC02 (`specone.status/1` gets `warnings`); `specone amend` cannot run while the spec is in spec_review, so the owner re-approves it with INPUT-ROBUST.
- 2026-12-23: CLI-WORKFLOW-AC04, CLI-WORKFLOW-AC05 amended: Amended by RUN-SCOPE: AC04 red and green may run the app's test narrowed to the spec's own test files and record scope: spec; AC05 a red or green run with scope: spec counts
- 2026-12-23: Amended by AC-HASH-FULL-AC04: AC02 compares with `previous_ac_hashes` by the rule of `previous_hash_version` (absent means version 1). AC text unchanged.
- 2026-12-23: AC04: make's missing-target error (`No rule to make target`, `don't know how to make`) counts as a command that could not run, never red or green, like exit 127 (owner decision 2026-12-23).
- 2026-12-23: To be amended by CLEAN-RUN (CLEAN-RUN-AC01): with an app's `clean_run`, CLI-WORKFLOW-AC04's verify runs run in a clean checkout of HEAD and the record may have `checkout`. Applies only through `specone amend` after the owner approves CLEAN-RUN; AC text unchanged now.
- 2026-12-23: Amended by CLEAN-RUN (CLEAN-RUN-AC01): AC04's command runs in a clean checkout of HEAD for a verify run (and a green run with `--skip-proven`) of an app with `clean_run = true`, and the run then has `checkout: "clean"` (owner approval of CLEAN-RUN, D0034).
- 2026-12-23: CLI-WORKFLOW-AC04 amended: CLEAN-RUN: verify runs of an app with clean_run run in a clean checkout of HEAD (CLEAN-RUN-AC01)
- 2026-12-24: Done (full lane); change note changes/2026-12-24-cli-workflow.md.
- 2026-12-25: Amended by AGENT-LOOP-AC05: CLI-WORKFLOW-AC03: the done guard does not need a run of the spec's front matter `test` when it equals the app's `test` and `check` is set. AC text unchanged.
- 2026-12-25: CLI-WORKFLOW-AC10 amended: fix: testrun --timeout did not stop a run: the timeout clock paused while the Mac slept and processes in their own session escaped the group kill
- 2026-12-25: Done (quick lane); change note changes/2026-12-25-cli-workflow.md.
- 2026-12-25: Amended by E2E-FIXES: CLI-WORKFLOW-AC01, CLI-WORKFLOW-AC04, CLI-WORKFLOW-AC06: `--app` is checked (AC01); red and green runs are recorded only in `implementing` (AC04); the text output shows the workflow `state` only and `--json` keeps `status` (AC06) (owner decision 2026-12-25). AC text unchanged.
- 2026-12-27: Amended by DONE-LEAN-AC03: a run's "counts as at HEAD" rule also allows the spec's own `spec.md` when its AC and test-field hashes are unchanged since the run's commit and its `code` list keeps every entry it had then (owner approval of DONE-LEAN, D0034). No AC changed.
- 2026-12-27: Amended by SECRET-MASK-AC02: CLI-WORKFLOW-AC04: secret values are masked in the whole output before the last 4,000 characters are kept. AC text unchanged.
- 2026-12-27: Amended by SHARED-TREE: CLI-WORKFLOW-AC03: other specs' uncommitted record files (`review.sarif`, `pr.md`, `changes/<name>.md`, `spec.md` with unchanged AC and test-field hashes) no longer make a run or review dirty or block done; the Glossary "Dirty" changes the same way (SHARED-TREE-AC01). AC text unchanged.
- 2027-01-01: Constraints name the `SPECONE_TESTRUN_<hex>` variable (review F3); TIMEOUT-SWEEP closes the Linux part of F5. No AC changed.
