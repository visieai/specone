---
id: SKILL-FIX
title: /specone:fix: spec-driven bug fix
status: draft
owner: akmamun
app: plugin
code: [plugin/skills/fix/]
tests: [evals/fix/]
depends_on: [SKILL-BUILD]
last_reviewed: 2026-11-30
---

# /specone:fix: spec-driven bug fix

## Purpose

`/specone:fix` fixes a bug the spec-driven way (D0019). First it writes the correct behavior as an AC in the spec that owns it. Then it proves the bug with a test that fails. Only then does it change the code. This way the spec stays true and the bug cannot quietly come back.

## Users and scenarios

- `/specone:fix Password reset link still works after it was used`.

## Requirements

- When fixing, the system shall write the correct behavior as an approved AC, then reproduce the bug with a failing test before changing code.
- When the bug cannot be reproduced, the system shall ask for more information instead of guessing.
- When the fix finishes or stops, the system shall suggest one next step.

## Acceptance criteria

### SKILL-FIX-AC01: Owning spec

- **Given** a bug description
- **When** `/specone:fix` runs
- **Then** specone finds the spec that owns the behavior from `code` paths and AC references; when several specs match, it lists them and asks the user to pick one; when none exists, it creates one with a short ID it picks and says, in a project with two or more apps with the app `specone map` found for the bug's files (or the app whose path holds them), and passes `--app <app>` to `specone new`; it asks no question for either

### SKILL-FIX-AC02: Correct behavior as an AC

- **Given** the owning spec
- **When** the fix is prepared
- **Then** an AC describing the correct behavior is added or corrected; a `done` spec is first moved from `done` to `draft`, a spec in progress moves to `spec_review`; and `specone approve` is required before the test is written

### SKILL-FIX-AC03: Reproduce first

- **Given** the approved AC
- **When** the test is written
- **Then** `specone testrun <id> --phase red` fails because of the new test's assertions (as in SKILL-IMPLEMENT-AC03), recorded before any code change; if the new test passes on the current code, specone reports that the bug was not reproduced, asks the user for steps or input, names the evidence that would reproduce it (the exact request or input, the logs, the data involved without secrets or personal data, the version that ran), and changes no code

### SKILL-FIX-AC04: Lane and finish

- **Given** a reproduced bug
- **When** the fix continues
- **Then** it uses the quick lane when the D0017 `[quick]` thresholds hold, and runs the remaining build steps through done with the build of `/specone:spec` (SKILL-BUILD), knowledge step included; the change note has the line `- Type: fix` and lists the fix AC
- **And** the last message gives exactly one next step from `specone next --json` and offers to run it (D0023)

## Constraints and non-goals

- Never changes unrelated behavior; extra changes need their own spec.

## Glossary

- **Red run:** a recorded test run that must fail. It proves the test catches the bug.
- **Owning spec:** the spec whose `code` paths or ACs cover the broken behavior.

## Open questions

## History

- 2026-11-30: Created in Step 0.4.
- 2026-11-30: Revised after product-owner review (findings [37], [48]).
- 2026-11-30: Fixed cross-spec issues and trimmed (red-run reference now SKILL-IMPLEMENT-AC03; added the next-step line; merged the change note into AC04; 5 to 4 ACs).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Changed by owner-accepted recommendation (Phase 1 checkpoint Q2): AC01 asks which app in a multi-app project (or uses the app `specone map` found) and passes `--app` to `specone new`.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS sections B.2 and C1)): AC01 picks the new spec's ID and app without a question; AC04 finishes with the build of `/specone:spec`. `/specone:fix` sets specone up on first use (SKILL-INIT-AC05).
- 2026-12-02: Prose only, no AC text changed (owner plan 2026-12-02 (PROGRESS sections C.2), recheck round 3): the reproducing test is written by a fresh test-writer where the tool has subagents; one matching spec that says nothing about the behavior does not own the bug (AC01 "owns the behavior").
- 2026-12-06: Changed by the accepted path-to-1.0 proposal (item 3.4, production-only bugs): AC03 names the evidence to collect after "bug not reproduced".
- 2026-12-06: Renamed the state `po_review` to `spec_review` and the metrics kind `po_finding` to `spec_finding` (owner decision D0048), name only.
- 2026-12-07: Changed by HUMAN-ONLY (owner-approved, D0051 item 5): AC02: the owner runs `specone approve`; the skill shows the command and never runs it.
