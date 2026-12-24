---
id: NO-BEHAVIOR-CHANGE
title: A fix with no behavior change waives only the red/green guard
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/state.py, plugin/cli/src/specone/workflow.py, plugin/skills/implement/SKILL.md, plugin/skills/verify/SKILL.md, plugin/skills/review/SKILL.md, plugin/cli/src/specone/templates/skills/, docs/schemas/state-1.schema.json, docs/schemas/move-1.schema.json, docs/cli-json.md]
tests: [plugin/cli/tests/]
depends_on: [CLI-STATE, CLI-WORKFLOW, CLI-APPROVE, SKILL-IMPLEMENT, SKILL-VERIFY, SKILL-REVIEW]
last_reviewed: 2026-12-24
---

# A fix with no behavior change waives only the red/green guard

## Purpose

When the review or verify sends a spec back for a fix that changes no
behavior (a lint error, a type error, a nit), there is no new failing test
to record, so leaving `implementing` is refused with `red_green_missing`.
Today the agent then moves on with `--force`, which overrides every
forceable refusal at once, including a missing task review and open major
findings. This spec adds `--no-behavior-change`: it waives only the
red/green guard, still needs a passing green run, says so in the history,
and leaves every other guard in place. The fix steps of the implement,
review and verify skills use it instead of `--force` (decision D0051,
item 4).

## Users and scenarios

- Verify finds a lint error. The agent fixes it, records a passing green
  run and leaves `implementing` with `--no-behavior-change`; the history
  shows the waiver.
- A task review is still missing. `--no-behavior-change` does not help;
  the move is refused until the review is recorded.

## Requirements

- When `specone state set` gets `--no-behavior-change` on the move out of
  `implementing`, the system shall waive only the red/green guard, require
  a passing green run, and record the waiver in the history.
- The fix steps of the implement, review and verify skills shall use
  `--no-behavior-change` and never tell the agent to run `--force`.

## Acceptance criteria

### NO-BEHAVIOR-CHANGE-AC01: Only the red/green guard is waived

- **Given** a spec in `implementing` with a passing green run since it last
  entered `implementing`, whose only refusal for the move to its next
  state (`reviewing` in the full lane, `verifying` in the quick lane) is
  `red_green_missing`
- **When** `specone state set <ID> <next> --no-behavior-change --note <why>`
  runs
- **Then** the move succeeds; its history entry has `no_behavior_change:
  true` and the note; the `specone.move/1` output has `no_behavior_change:
  true` and `forced: false`

### NO-BEHAVIOR-CHANGE-AC02: Other refusals still apply

- **Given** a spec whose move is refused with `red_green_missing` and at
  least one other refusal (for example `task_review_missing` or
  `open_majors`)
- **When** the move runs with `--no-behavior-change`
- **Then** it exits 1, `moved` is false, `refusals` lists every refusal
  except `red_green_missing`, the text output does not suggest `--force`,
  and nothing is written

### NO-BEHAVIOR-CHANGE-AC03: A passing green run is still needed

- **Given** a spec in `implementing` with no passing counted green run
  since it last entered `implementing` (none, or the last one failed); a
  green run counts when it used the configured test command or was
  spec-scoped (`scope: "spec"` or the resolved `test_spec`, RUN-SCOPE), as
  the red/green guard counts it
- **When** the move runs with `--no-behavior-change`
- **Then** it is refused with the non-forceable refusal `green_missing`,
  which names the command to run (`specone testrun <ID> --phase green`
  with no `--cmd`, as the fix steps of the skills do), and nothing is
  written

### NO-BEHAVIOR-CHANGE-AC04: The flag is checked

- **Given** any spec
- **When** `--no-behavior-change` is given without a non-empty `--note`,
  together with `--force`, or on any move other than `implementing` to
  `reviewing` or `verifying`
- **Then** the command exits 2 with a usage error naming the problem, and
  nothing is written

### NO-BEHAVIOR-CHANGE-AC05: Fix steps use it

- **Given** the implement, review and verify skills and their portable
  copies
- **When** the no-behavior fix step is read
- **Then** it runs a green test run and then `specone state set <ID>
  <next> --by specone --no-behavior-change --note ...`, and no skill text
  tells the agent to run `--force` (a sentence forbidding it is allowed)

## Constraints and non-goals

- This spec amends SKILL-VERIFY-AC03, SKILL-REVIEW-AC04 and the
  CLI-APPROVE constraint on the forced override (D0051 item 4): their
  no-behavior fix uses `--no-behavior-change --note`, not `--force`. Each
  amended spec gets a History line.
- The passing green run must use the configured test command or be
  spec-scoped (RUN-SCOPE) and be recorded with every feature file
  committed (as for verify runs); with neither, no green run counts, so the
  flag cannot be used.
- `--force` keeps its meaning for the owner; this spec only stops the fix
  steps from using it.
- `no_behavior_change` is an optional history entry field in the state
  schema and a field of the `specone.move/1` output (false without the
  flag).
- Non-goal: checking that a fix really changes no behavior; the review and
  verify that follow cover it. Non-goal: counting these moves in metrics or
  warning about them in `specone validate`.
- No new dependency.

## Glossary

- **Red/green guard:** the CLI check that refuses leaving `implementing`
  unless a failing red test run and a later passing green run were
  recorded; its refusal code is `red_green_missing`.
- **Fix mode:** the implement step after the review or verify sent a spec
  back to `implementing`.
- **Refusal:** a reason the CLI gives for not making a move; a forceable
  one can be overridden with `--force`.
- **Full lane / quick lane:** the two build paths; leaving `implementing`
  goes to `reviewing` in the full lane and `verifying` in the quick lane.
- **Portable copies:** the copies of the skills for AI tools other than
  Claude Code, in `plugin/cli/src/specone/templates/skills/`.
- **History entry:** one recorded move in the spec's `state.json`.

## Open questions

## History

- 2026-12-07: Created (owner: "do", D0051 item 4).
- 2026-12-07: Spec review findings applied: a passing green run is still
  needed (AC03); the flag only on the move out of `implementing` (AC04);
  the review skill and the amended specs named; no `--force` hint; schemas
  in the code list; glossary.
- 2026-12-12: Changed by RUN-HASH (owner-approved): the passing green run must use the configured test command, matched by `command_sha256` (masked text only for runs recorded before it).
- 2026-12-23: NO-BEHAVIOR-CHANGE-AC03 amended: Owner decision 2026-12-23 (audit): AC03 - a spec-scoped green run (scope spec or the resolved test_spec) satisfies --no-behavior-change, as the red/green guard counts it; the refusal names the testrun command the skills use.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-no-behavior-change.md.
