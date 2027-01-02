---
id: VERIFY-ONCE
title: One clean verify run at a commit counts for every spec with the same command
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [DONE-LEAN, FLOW-TRIM, VERIFY-CHECK, RUN-HASH, CLI-WORKFLOW]
last_reviewed: 2026-12-24
---

# One clean verify run at a commit counts for every spec with the same command

## Purpose

When several specs close together, each one runs the same app `check` at the same commit. In the v0.31.0 batch, 16 specs ran `make check` at one commit: 16 identical runs of about 5 minutes each. Today `--skip-proven` skips a verify run only when the same spec already passed its own `test` command. It never skips `check` and never looks at other specs. This change lets one clean passing run count for every spec. The command must be byte-identical, run in the same folder, at the same commit. Each spec still records its own proof, marked `proven_by`. So a batch runs `check` once per round for each app folder and command.

## Users and scenarios

- A developer closes 10 specs at one commit: the first spec runs `check`; the other 9 record a reused run in seconds.
- A run failed for any spec at that commit: no spec may reuse a passing run of that command there, and no reused run of it counts at done.

## Requirements

- When `testrun --phase verify --skip-proven` finds no own proof but finds a source run (see Glossary) recorded by another spec, the system shall record a `verify` run for this spec marked `proven_by` and not run the command.
- When the work tree has uncommitted feature files, the command or its folder differs, any spec has a failed run (see Glossary) of that command in that folder at that commit, or any spec's `state.json` cannot be read, the system shall not reuse a run and shall run the command.
- When the spec moves to `done`, the system shall accept a `proven_by` run as it accepts the spec's own verify run, unless a failed run of that command at that commit exists.
- When verify runs `check`, the system shall pass `--skip-proven` from the verify skill.

## Acceptance criteria

### VERIFY-ONCE-AC01: A clean passing run of another spec is reused and recorded

- **Given** spec A has a `green` or `verify` run with `matched` true, `dirty` false, `commit` equal to HEAD, and no `proven_by`
- **And** spec B (any app) is in `verifying`, has no own proof (DONE-LEAN-AC02), and has no uncommitted feature files
- **When** `specone testrun B --phase verify --cmd "<command>" --skip-proven --json` runs with the same `command_sha256` and the same `cwd` as A's run
- **Then** the command is not run, and exit is 0
- **And** B's `state.json` gets one `verify` run with B's current `move_index`, `matched` true, `dirty` false and `proven_by: "A"`
- **And** that run copies A's `command`, `command_sha256`, `cwd`, `exit_code`, `timed_out`, `commit`, `duration_s`, `started_at`, `output_tail`, `collection_error` and, when present, `ignored_loaders`
- **And** the result has `skipped: "proven"`, `proven_by`, `run` (B's new record) and `proof` (A's run); the text names A, and repeats the `ignored_loaders` warning when that field is present
- **And** this works for any command, the app's `check` included, not only the spec's `test`
- **And** B's own proof (DONE-LEAN-AC02) is checked first and, when found, wins (records nothing, as today)
- **And** when B already has a passing `verify` run of the same `command_sha256` and `cwd` at HEAD since it last entered `verifying` (its own or `proven_by`), with no later failed run of it, nothing is run or recorded; the result has `skipped: "proven"` and that run as `proof`, as DONE-LEAN-AC02
- **And** when several specs have a source run, the newest by `started_at` is used, ties broken by spec ID
- **And** a run that itself has `proven_by`, or has no `command_sha256` or no `cwd`, is never a source, so proof never chains
- **And** `proven_by` is an optional string in every schema that carries a run record (`specone.testrun/1`, `specone.context/1`, `specone.handoff/1`, `specone.state/1`, `specone.state-list/1`, `specone.move/1`), and `docs/cli-json.md` lists it

### VERIFY-ONCE-AC02: Reuse is refused when the run may not cover this spec

- **Given** the setup of AC01 with one change
- **When** B runs `testrun --phase verify --skip-proven` with that command
- **Then** B runs the command itself (as without the flag) and the result has no `proven_by` when any of these holds:
  - B has uncommitted feature files, or the git state is unknown (`DIRTY_UNKNOWN` or `DIRTY_OTHER_TREE`);
  - A's run has `dirty` true or null;
  - the `command_sha256` or the `cwd` differs;
  - A's `commit` is not HEAD (a later commit with only runtime files does not count here);
  - any spec, A and B included, has a failed run of the same `command_sha256` and `cwd` at that commit, recorded before or after the passing run, whatever its `dirty` value.
- **And** a failed run with no `command_sha256` matches by masked command text (RUN-HASH-AC03), and one with no `cwd` matches any `cwd`, so it still refuses reuse
- **And** outside git, or with no commit (HEAD unknown), reuse is refused and the command runs
- **And** when any spec's `state.json` cannot be read or parsed, or is a symlink or special file, reuse is refused and the command runs; the text names that file

### VERIFY-ONCE-AC03: The done guard accepts a proven_by run

- **Given** spec B with a `proven_by` verify run recorded by AC01
- **When** B moves to `done`
- **Then** that run counts as B's own verify run of that command (for `check`, VERIFY-CHECK-AC03; for `test`, CLI-WORKFLOW-AC03), with the at-HEAD and last-run-passed rules unchanged
- **And** a later failed verify run of that command recorded by B still makes `done_verify_missing` as today
- **And** a `proven_by` run stops counting when any spec's `state.json` has a failed run (as AC02 matches it) of the same command and `cwd` at that commit, also one recorded after the reuse; the move is refused with `done_verify_missing`, naming that spec
- **And** a `proven_by` run also stops counting when any spec's `state.json` cannot be read as AC02 describes; the refusal names that file
- **And** a `proven_by` run whose `command_sha256` or `cwd` does not match a configured command counts for nothing, as any other run

### VERIFY-ONCE-AC04: The verify skill reuses the check run

- **Given** the verify skill (`plugin/skills/verify/SKILL.md`) and an app that sets `check`
- **When** it runs `check`
- **Then** it runs `specone testrun <ID> --phase verify --cmd "<check>" --skip-proven --json`, treats `skipped: "proven"` as a pass, and names the `proven_by` spec in its one-line result
- **And** `specone context <ID>` text adds `, proven by <ID>` to the run line of a reused verify run, and the status skill shows `proven by <ID>` on a spec's table row when its last run (the last `runs[]` item) has `proven_by`, which `specone status --json` gives as that row's `proven_by`

## Constraints and non-goals

- Amends DONE-LEAN-AC02 (`--skip-proven` records a run when the proof comes from another spec), FLOW-TRIM-AC04 (the flag works for any command, not only `test`) and VERIFY-CHECK-AC02 (the skill passes `--skip-proven` with `check`); each gets a History line.
- Code today: `run_testrun` starts at `plugin/cli/src/specone/workflow.py:2075`; its `--skip-proven` branch (about line 2100) calls `test_proven` (`workflow.py:774`), which covers only the spec's own `test`.
- Risk cover (v0.32 plan): only a clean run of a byte-identical command, in the same folder, at the same commit counts, so it ran over this spec's code too. Any failed run of it at that commit refuses reuse and refuses done.
- Same `cwd` is required, not the same app: two apps whose folder and command are the same ran the same thing; two apps in different folders did not.
- specone's own config runs root `make check` as `make -C ../.. check` from `plugin/cli` and `make -C .. check` from `review` (VERIFY-CHECK). Command and folder differ, so a mixed batch still runs `check` once per app. Accepted: same `cwd` is the owner's rule.
- Red runs never count as failed runs. Reason: a red run fails by design, before the code exists, so its failure says nothing about the code at a later commit.
- A failed green or verify run refuses reuse even when it is `dirty`. Reason: a flaky or failing check at that commit is a warning sign whatever the tree held.
- An unreadable `state.json` refuses reuse and makes `proven_by` runs not count. Reason: it may hide a failed run; reuse must never make a proof weaker.
- Only `specs_dir/*/state.json` of the project is read; specs in other worktrees or clones are not seen (their runs are not in this tree).
- Concurrent runs: two specs that start `check` at the same moment both run it; no lock is added. Reuse is only an optimisation and never makes a proof weaker.
- `cwd` is compared as the POSIX path relative to the project root (`spec.py:186`), so Windows and POSIX runs match.
- A command that differs only by a trailing `\r` has another hash (`command_sha256` strips only space, tab and newline) and is not reused. Accepted: safe, it just runs.
- Failure part-way: if writing B's record fails, the command reports the error and nothing is recorded; a re-run decides again.
- Not covered: git-ignored files that change a run (`ignored_loaders`, HARDENING-AC02). A source run with `ignored_loaders` is still reused; B's record copies that field so the warning stays visible.
- `specone context` text shows a `last run: <summary>` line for every spec that has a run (owner decision 2026-12-22); AC04's `, proven by <ID>` is appended to that line. Reason: the run line AC04 names did not exist yet.
- A failed run with no `command_sha256` also matches when its stored `command` equals the raw command as typed (an older CLI that masked less stored it unmasked). Reason: it only refuses reuse more often, never less, so a proof never gets weaker.
- No new dependency.

## Glossary

- **Source run**: another spec's `green` or `verify` run that AC01 may reuse.
- **Failed run**: a `green` or `verify` run with `matched` false or `timed_out` true (the command failed, timed out or did not start). Red runs never count.
- **`proven_by`**: the spec ID whose run a reused verify run copies.
- **Feature file**: any file that is not a runtime file (as in DONE-LEAN).
- **`dirty`**: true when the run was recorded with uncommitted feature files; null when that was unknown.
- **`matched`**: the run's result fit its phase; for green and verify, the command exited 0.
- **HEAD**: the current commit of the work tree.
- **`move_index`**: the count of state moves, which marks the verify round a run belongs to.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-22: Created (v0.32 plan item B1).
- 2026-12-22: Spec review applied: failed runs by any spec (also after reuse) refuse reuse and done; unreadable state.json refuses reuse; red runs excluded; re-runs, old runs, schemas and Windows named.
- 2026-12-22: Owner decision: `specone context` shows a `last run:` line for every spec; AC04 appends `, proven by <ID>` to it. AC text unchanged.
- 2026-12-23: Review F2, F3: Constraints name the `last run:` line and the raw-command match of a hash-less failed run. AC text unchanged.
- 2026-12-23: AC04's status-skill clause describes the skill as commit ebf42cf0 changed it: `proven by <ID>` on the table row, read from `specone state list` (end review F7).
- 2026-12-23: VERIFY-ONCE-AC04 amended: Commit ebf42cf0 changed the status skill to show proven by <ID> from specone state list on table rows (end review F7)
- 2026-12-23: VERIFY-ONCE-AC04 amended: v0.32 final audit: `specone state list --json` is megabytes on a large project, so the status skill reads `proven_by` from the `specone status --json` row it already reads
- 2026-12-23: VERIFY-ONCE-AC04 amended: v0.32 final audit fix (2026-12-23): AC text or test command aligned with the code
- 2026-12-24: Done (full lane); change note changes/2026-12-24-verify-once.md.
- 2026-12-27: Amended by SHARED-TREE: VERIFY-ONCE-AC02: other specs' uncommitted record files no longer count as B's uncommitted feature files; the reused run must still be at HEAD (SHARED-TREE-AC01). AC text unchanged.
- 2027-01-02: Amended by LEAN-OUTPUT-AC03: VERIFY-ONCE-AC04: the status skill shows the `proven by` mark on the rows it lists; `specone status --json` keeps it for every spec. AC text unchanged.
