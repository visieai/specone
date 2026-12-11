---
id: APPROVE-NO-ID
title: specone approve without an ID approves the one spec waiting
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/approve.py]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-APPROVE, APPROVE-BY-DEFAULT, APPROVE-PR, HUMAN-ONLY]
last_reviewed: 2026-12-11
---

# specone approve without an ID approves the one spec waiting

## Purpose

Approving is the one step only a person may run. Today it needs the spec ID
(`specone approve INIT-SUGGEST`), and the owner asked for it to be simpler: most
of the time exactly one spec is waiting for approval, so the ID adds typing but
no information. This change lets `specone approve` with no ID approve that one
spec, and say which spec it approved.

## Acceptance criteria

### APPROVE-NO-ID-AC01: One spec waiting is approved without its ID

- **Given** exactly one spec in `spec_review`
- **When** the owner runs `specone approve` with no ID
- **Then** that spec is approved exactly as `specone approve <ID>` would
  approve it (same checks, refusals and `specone.approve/1` output), and the
  output names the spec's ID and title

### APPROVE-NO-ID-AC02: Several waiting: the current branch decides, else the choices

- **Given** two or more specs in `spec_review`
- **When** the owner runs `specone approve` with no ID
- **Then** if the checked-out git branch is the branch of exactly one of them
  (the branch `specone branch` names for it, `feat/<id-lower>`), that spec is
  approved as in AC01; otherwise it approves nothing, exits 2, and lists each
  waiting spec's ID and title with the command to approve one by ID

### APPROVE-NO-ID-AC04: Nothing waiting is refused

- **Given** no spec in `spec_review`
- **When** the owner runs `specone approve` with no ID
- **Then** it approves nothing, exits 2 and says no spec is waiting for approval

### APPROVE-NO-ID-AC03: The human-only rules are unchanged

- **Given** an AI agent in Claude Code
- **When** it runs `specone approve` with or without an ID (also with `--pr`)
- **Then** the HUMAN-ONLY guard blocks it as before; `--pr` without an ID uses
  the same one-waiting-spec rule

### APPROVE-NO-ID-AC05: The picked spec is always shown, and edge cases are safe

- **Given** `specone approve` with no ID
- **When** it picks a spec (AC01, AC02)
- **Then** the output (text and `--json`) names the picked spec's ID, title and
  how it was picked (`only waiting` or `current branch`); a spec waiting for
  re-approval after an AC change counts as waiting; specs in any other state
  are never picked; a detached HEAD, a branch that is not a spec branch, or a
  spec branch whose spec is not waiting never picks a spec (AC02's list or
  AC04 applies); the branch name is matched with the same function
  `specone branch` uses to name it, exactly, never by prefix

## Constraints and non-goals

- `specone approve <ID>` works exactly as before; the ID only becomes optional
  (an additive change to the command).
- `specone next` and the skills show `specone approve` without the ID when that
  spec is the only one waiting; docs/cli-json.md, the README and the guide say so.
- No new dependency.

## History

- 2026-12-11: Created (owner: "yes add approve without ID").
- 2026-12-11: The current branch picks the spec when several wait (owner question).
- 2026-12-11: AC05 (owner: make sure it gets the right spec and no bug): picked spec always shown; every edge case named.
