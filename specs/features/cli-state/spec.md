---
id: CLI-STATE
title: Pipeline state machine
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/state.py]
tests: [plugin/cli/tests/test_state.py]
depends_on: [CLI-CORE, CLI-PROJECT]
last_reviewed: 2026-11-30
---

# Pipeline state machine

## Purpose

Every spec moves through a fixed series of steps, called the pipeline (brief section 5). For example: `draft`, then `spec_review`, then `approved`, and so on until `done`. The current step is the spec's state. specone saves it in a state file, and only the CLI writes that file. This has two benefits. Work can continue in a new session exactly where it stopped. And nobody can skip a step by accident, because the CLI refuses moves that the rules do not allow. Approval and the forced override are in CLI-APPROVE.

## Users and scenarios

- A skill moves a spec from `planned` to `implementing` when the plan is ready.
- A developer comes back the next day. specone reads the state file and knows where the spec stopped.
- A spec waits on a question. It is moved to `blocked`, and later returns to the step it came from.
- Two skills update the same spec at the same moment, and no update is lost.

## Requirements

- When a move to another state is requested, the system shall allow it only if the transition table for the spec's lane allows it.
- When a move happens, the system shall add an entry to the spec's history with from, to, time, actor and note.
- When a move goes backward (brief section 5 table), the system shall mark it as rework in the history.
- When a spec is blocked, the system shall remember the state it came from and the question it waits on.
- When the state is read, the system shall print it as JSON in the `specone.state/1` format.
- When a second process writes the same state file while the first holds the lock, the system shall wait for the lock and keep both updates.

## Acceptance criteria

### CLI-STATE-AC01: Allowed and refused moves

- **Given** a spec in some state
- **When** `specone state set <id> <state> --by <name> --note <text>` runs
- **Then** a move the transition table for its lane allows (brief section 5, D0017, plus the `approved` to `verifying` amend path that AMEND-PROOF-AC03 guards) changes the state and adds a history entry with from, to, time, actor and note, and a backward move from the brief section 5 table is marked `rework: true`; a move the table does not allow exits 1, lists the allowed next states and the command for the first allowed state, and leaves the state file unchanged

### CLI-STATE-AC02: Blocked, cancelled and done

- **Given** a spec in an active state S
- **When** `specone state set <id> blocked --question <text>` runs
- **Then** the state file stores `blocked_from` = S and the question (secret values in the question and in move notes are masked as `***`, since the state file is committed); without `--question` it is a usage error (exit 2); from `blocked` only S, `spec_review` (a rework move that clears the approval, CLI-APPROVE-AC02) or `cancelled` are allowed, and leaving `blocked` without `--note` (the answer to the question) is a usage error (exit 2); `cancelled` allows no move at all; and `done` allows only `draft`

### CLI-STATE-AC03: Quick-lane shortcuts

- **Given** a quick-lane spec in `approved` with no `design.md`, and a quick-lane spec in `implementing` with a failing red run followed by a passing green run
- **When** the first is moved to `implementing` and the second to `verifying`
- **Then** both moves succeed; and for full-lane specs in the same situation both moves exit 1 and list the allowed next states (`planned` from `approved`, `reviewing` from `implementing`)

### CLI-STATE-AC04: Read the state

- **Given** a project with two specs, one with a state file and one without
- **When** `specone state get <id> --json` and `specone state list --json` run
- **Then** `get` prints `specone.state/1` with `id`, `state`, `lane`, `approval`, `blocked_from`, `question`, `runs` and `history`; `list` prints one entry per spec; the spec without a state file is shown as `draft`, lane `full`; and an unknown ID, a state file that is not valid JSON, or a `schema_version` other than 1 makes `get` and `set` exit 1 with a message naming the ID or file, without overwriting the file

### CLI-STATE-AC05: Safe writes

- **Given** one `specone state set` that holds the lock on a spec's state file
- **When** a second `specone state set` for the same spec runs
- **Then** the second waits until the lock is free and then writes; the history has both entries; and the file always parses as JSON with `schema_version` 1, because each write goes to a temporary file that is then renamed over the old one

### CLI-STATE-AC06: Verify round count

- **Given** a spec with three `verifying -> implementing` moves whose notes start `verify failed:`, the first before its last move into `approved`, and a metrics `question` entry with step `verify` recorded between the second and the third
- **When** `specone state get <id> --json` runs
- **Then** `verify_rounds` is 1: it counts the `verifying -> implementing` moves whose note starts `verify failed:` after the last move into `approved` and after the latest metrics `question` entry with step `verify`; with no such move it is 0

## Constraints and non-goals

- Only the CLI writes `<spec folder>/state.json`.
- Each write goes to a temporary file first, which is then renamed over the old file in one step. A reader never sees a half-written file.
- The state file format is a public contract (D0011).
- Phase 1 runs steps one after another (SKILL-BUILD), so a simple lock is enough. Many parallel writers, lock timeouts and stale-lock recovery are Phase 2.
- Guards that need other parts of specone are in other specs: approval, clearing the approval on a move to `spec_review`, and the forced override in CLI-APPROVE (AC01, AC02, AC04); the plan, red-before-green and done guards in CLI-WORKFLOW (AC03, AC05); open review blockers in CLI-FINDINGS-AC03.

## Glossary

- **State**: the pipeline step a spec is in now, for example `approved` or `implementing`.
- **Transition (move)**: a change from one state to another.
- **Lane**: `full` (default) or `quick` for small changes (D0017). The quick lane skips the plan.
- **Active state**: any state except `blocked`, `cancelled` and `done`.
- **Rework**: a backward move, for example `reviewing` back to `implementing`. It is counted in the metrics.
- **Red run / green run**: a recorded test run that must fail (red, before the code exists) or pass (green, after the code is written). See CLI-WORKFLOW.
- **Lock**: a small file that tells other processes the state file is being written.

## Open questions

## History

- 2026-11-30: Created in Step 0.4.
- 2026-11-30: Revised after product-owner review (findings [7], [11], [12], [13], [43]). Approval, stale approval and the forced override moved to the new spec CLI-APPROVE (finding [13]); ACs renumbered.
- 2026-11-30: Fixed cross-spec issues and trimmed (7 to 5 ACs: allowed and refused moves merged; unknown spec and broken state file merged into reading the state; clearing the approval on `po_review` left to CLI-APPROVE; open-blocker guard listed).
- 2026-11-30: Final consistency pass (AC05 cut to atomic write-then-rename plus a simple lock, because Phase 1 is sequential; dropped the 20-process, lock-timeout and stale-lock rules).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-4-review-followups.md item 20): AC02 needs `--note` to leave `blocked`.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-5-followups.md item 17): AC02 also allows `blocked` to `po_review`.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-6-followups.md item 12): new AC06 `verify_rounds` in `specone.state/1`.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS section D.3, security recheck round 3): AC02 masks secret values in the question and move notes.
- 2026-12-04: AC01 refused moves name the command for the first allowed state (accepted follow-up item 6).
- 2026-12-05: Changed by owner decision D0045 (per-spec files in the spec folder): Constraints, the state file is `<spec folder>/state.json`; its lock stays in the local `.specone/state/` folder.
- 2026-12-06: Renamed the state `po_review` to `spec_review` and the metrics kind `po_finding` to `spec_finding` (owner decision D0048), name only.
- 2026-12-23: To be amended by AMEND-PROOF (AMEND-PROOF-AC03): CLI-STATE-AC01's transition table gains a guarded `approved` to `verifying` move for the amend path. Applies only through `specone amend` after the owner approves AMEND-PROOF; AC text unchanged now.
- 2026-12-23: CLI-STATE-AC01 updated to today's behavior before baseline approval: the transition table also has the guarded `approved` to `verifying` amend path (AMEND-PROOF-AC03).
