---
id: GREEN-ONCE
title: One full green run at a commit proves green for every spec
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/workflow.py, plugin/cli/src/specone/shared_proof.py, plugin/cli/src/specone/state.py, plugin/skills/implement/when-stuck.md, plugin/skills/verify/failures.md, plugin/cli/src/specone/templates/skills/, docs/cli-json.md, docs/guide.md]
test: make -C ../.. test-spec SPEC=GREEN-ONCE
tests: [plugin/cli/tests/]
depends_on: [VERIFY-ONCE, NO-BEHAVIOR-CHANGE, DONE-LEAN, RUN-HASH, RUN-SCOPE, CLI-WORKFLOW]
last_reviewed: 2026-12-24
---

# One full green run at a commit proves green for every spec

## Purpose

Some moves need a passing green run of the app's full test command: the `--no-behavior-change` exit from `implementing` (NO-BEHAVIOR-CHANGE-AC03) and the amend path (AMEND-PROOF). When a review or verify round sends several specs back for a lint or type fix, each spec runs the same full suite at the same commit. VERIFY-ONCE already lets one clean passing run count for every spec, but only for `verify` runs. This spec extends the same rule to `green` runs. `specone testrun <ID> --phase green --skip-proven` records a green run marked `proven_by` when another spec has a clean passing run of the same command, in the same folder, at the current commit. A failed run of that command at that commit, by any spec, spoils the reuse, as in VERIFY-ONCE.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| Full-suite green runs when N specs leave `implementing` with `--no-behavior-change` at one commit | N | 1 |
| Time for each of the other N-1 green runs (specone's `make test`: about 2 minutes) | about 2 minutes | under 1 second |
| Reused green runs that count after a failed run of that command at that commit | not possible today | 0 (refused) |

How measured: CLI tests for AC01 to AC03; in the next batch, count per commit the green runs with `proven_by` and the full-suite green runs in the specs' `state.json` files (target: one full run per commit).

## Users and scenarios

- The verify round sends 5 specs back for a lint fix. The agent commits the fix once. The first spec runs the full `test`; the other 4 record a green run `proven_by` the first and leave `implementing` with `--no-behavior-change` in seconds.
- Another spec's full `test` failed at that commit: no spec may reuse a passing run of it there, and a green run reused earlier stops counting.

## Requirements

- When `testrun --phase green --skip-proven` finds no own proof but finds a source run recorded by another spec, the system shall record a `green` run for this spec marked `proven_by` and not run the command.
- If the spec has uncommitted feature files, the command or folder differs, any spec has a failed run of that command in that folder at that commit, or any spec's `state.json` cannot be read, then the system shall not reuse a run and shall run the command.
- When a spec leaves `implementing` with `--no-behavior-change`, the system shall count an unspoiled `proven_by` green run as a green run of that command.
- When a skill's no-behavior fix step records its green run, the system shall pass `--skip-proven`.

## Acceptance criteria

### GREEN-ONCE-AC01: A clean passing run of another spec is reused as a green run

- **Given** spec A has a `green` or `verify` run with `matched` true, `dirty` false, `commit` equal to HEAD, and neither `proven_by` nor `scope`
- **And** spec B is in `implementing` and has no uncommitted feature files
- **When** `specone testrun B --phase green --skip-proven --json` runs, and the command it resolves (see the command-choice clause) has the same `command_sha256` and `cwd` as A's run
- **Then** unless B has its own proof (see the own-proof clause), the command is not run, exit is 0, and B's `state.json` gets one `green` run with B's current `move_index`, `matched` true, `dirty` false and `proven_by: "A"`, copying the fields VERIFY-ONCE-AC01 copies
- **And** the result has `skipped: "proven"`, `proven_by`, `run` and `proof`, and the text names A, as in VERIFY-ONCE-AC01
- **And** (command choice) with `--skip-proven`, a green run resolves `--cmd`, else the app's `test`, else the front matter `test`; it is never narrowed and never uses `test_spec` (RUN-SCOPE-AC01, AC05)
- **And** (own proof) when B already has its own passing green run of that command and `cwd` at HEAD since it last entered `implementing`, with no later failed run of it, nothing is run or recorded; the result has `skipped: "proven"` and that run as `proof`
- **And** `--skip-proven` with `--phase red` stays a usage error (exit 2)

### GREEN-ONCE-AC02: Reuse is refused when the run may not cover this spec

- **Given** the setup of AC01 with one change
- **When** B runs `testrun --phase green --skip-proven` with that command
- **Then** B runs the command itself (as without the flag) and the result has no `proven_by`, in each case VERIFY-ONCE-AC02 lists: B has uncommitted feature files or the git state is unknown; A's run is `dirty` true or null; the hash or `cwd` differs; A's `commit` is not HEAD; any spec has a failed green or verify run of that command and `cwd` at that commit; there is no git or no HEAD; any spec's `state.json` cannot be read (the text names that file)
- **And** the same happens when A's only passing run has `scope: "spec"` (it ran only A's own tests) or has `proven_by` (proof never chains)
- **And** when B is not in `implementing`, nothing is reused and the command runs

### GREEN-ONCE-AC03: The no-behavior-change move counts an unspoiled reused green run

- **Given** spec B in `implementing` whose last green run of a configured test command since it entered `implementing` is a `proven_by` run recorded by AC01
- **When** `specone state set B <next> --no-behavior-change --note -` runs
- **Then** that run counts as B's passing green run (NO-BEHAVIOR-CHANGE-AC03), and the move succeeds when nothing else refuses it
- **And** when any spec's `state.json` has a failed green or verify run of the same command and `cwd` at that commit, recorded before or after the reuse, the run does not count: the move is refused with `green_missing`, and the message names that spec
- **And** when any spec's `state.json` cannot be read, the run does not count, and the message names that file
- **And** a `proven_by` green run never counts as the green run of the red-green guard (CLI-WORKFLOW-AC05): red then green stays the spec's own proof

### GREEN-ONCE-AC04: The no-behavior fix steps reuse the green run

- **Given** the no-behavior fix steps in `plugin/skills/implement/when-stuck.md` and `plugin/skills/verify/failures.md`, and their portable copies
- **When** they record the green run before `--no-behavior-change`
- **Then** they run `specone testrun <ID> --phase green --skip-proven --json` and treat `skipped: "proven"` as a passing green run
- **And** no other green run in the skills passes `--skip-proven`

## Constraints and non-goals

- Proof strength: a reused green run is a run of the byte-identical command, in the same folder, at the same commit, with a clean tree, so it ran over this spec's committed code. Any failed run of it at that commit refuses reuse and spoils earlier reuse. A spec-scoped source run never counts. The red-green guard ignores reused runs. So no guard accepts less than today.
- Reuses the VERIFY-ONCE code (`shared_proof.py`: `all_runs`, `failed_by`, `source_run`, `spoiled`) and its definitions of source run and failed run. AMEND-PROOF uses the same source and spoil rules for its proof.
- Red runs never count as failed runs (VERIFY-ONCE Constraints).
- A `proven_by` green run also counts as the `test` proof of DONE-LEAN-AC02 at done, with VERIFY-ONCE-AC03's spoil rules. Reason: an own clean passing green run of that command at HEAD counts there today.
- The app's `test` comes before the front matter `test` only with `--skip-proven`. Reason: the front matter `test` is often spec-scoped (specone sets `make -C ../.. test-spec SPEC=<ID>`), which no other spec can share. Without the flag, the command choice is unchanged (CLI-WORKFLOW-AC04, RUN-SCOPE).
- The reused run keeps the copied `commit`, `started_at` and `duration_s` of its source, as VERIFY-ONCE does; `move_index` is B's.
- `proven_by` is already an optional run field in every schema (VERIFY-ONCE-AC01); no schema change. `docs/cli-json.md` says green runs may carry it.
- Concurrent runs: two specs that start the full `test` at once both run it; no lock is added. Reuse is only an optimisation.
- Standard: pytest's cache, Bazel and Gradle reuse a test result when the inputs are the same. Here the input key is the commit, the command hash and the folder; unlike Bazel, no file-level hashing is added. Spec Kit, Kiro and OpenSpec record no test runs.
- Non-goal: reusing red runs, or reusing runs across commits.
- Amends, through `specone amend` and the owner's approval once this spec is approved: DONE-LEAN-AC02 (`--skip-proven` with `--phase green` is no longer a usage error). It has a History line now. NO-BEHAVIOR-CHANGE-AC03 and AC05 and CLI-WORKFLOW-AC05 keep their text: a reused run is a green run of the configured command, and the skill still runs a green test run.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.
- No new dependency, no new command and no new flag.

## Glossary

- **Source run**: another spec's `green` or `verify` run that AC01 may reuse (VERIFY-ONCE).
- **Failed run**: a `green` or `verify` run with `matched` false or `timed_out` true (VERIFY-ONCE).
- **`proven_by`**: the spec ID whose run a reused run copies.
- **Spoiled**: a reused run that no longer counts, because a failed run of its command exists at its commit or a `state.json` cannot be read.
- **Full test command**: the app's `test` in `.specone/config.toml`, which runs the whole suite.
- **Feature file**: any file that is not a runtime file (DONE-LEAN).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-23: Created (owner: all 8 improvements in v0.32).
- 2026-12-24: Done (full lane); change note changes/2026-12-24-green-once.md.
