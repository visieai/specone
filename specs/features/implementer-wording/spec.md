---
id: IMPLEMENTER-WORDING
title: Implementer: lane scope, replan route, no second way, focused tests, turn cap
status: draft
owner: akmamun
app: cli
code: []
tests: []
depends_on: [SKILL-IMPLEMENT]
last_reviewed: 2026-12-12
---

# Implementer: lane scope, replan route, no second way, focused tests, turn cap

## Purpose

The implementer agent and the implement skill disagree in five places. The
agent is told to read a `design.md` the quick lane never has. A file outside
the plan has two routes (ask the user, or replan). The agent has no rule to
stop instead of writing a second way of doing a known thing. It runs the
whole test suite on every task, which costs time and tokens. And the host's
turn cap equals specone's tool-call budget, so an agent can be cut off before
it writes its handoff. This spec fixes the wording and the cap. It changes
no CLI behaviour and adds no dependency.

## Users and scenarios

- An agent builds a spec in the quick or full lane with the implementer and
  test-writer agents.
- The owner is asked only real decisions, not "may the plan change?".

## Requirements

- When the implementer works in the quick lane, the system shall not send it
  to a `design.md`.
- When a full-lane implementer needs a file outside the plan, the system
  shall replan without asking the user, once.
- When a `patterns` entry covers the need but does not fit, the implementer
  shall stop and say so instead of writing a second way.
- While coding a task, the implementer shall run only the tests of its ACs.
- While an agent runs, the host's turn cap shall be above the tool-call
  budget, so the agent can return `handoff`.

## Acceptance criteria

### IMPLEMENTER-WORDING-AC01: Implementer scope by lane

- **Given** `plugin/agents/implementer.md`
- **When** it describes what to read and which files it may change
- **Then** it says to read `design.md` only when `specone context` returns one
  (`design.file`), which the quick lane never does
- **And** in the quick lane any non-test file the task needs may change, and
  the full lane keeps the Files to change lock; the description line says
  the same

### IMPLEMENTER-WORDING-AC02: One route for a file outside the plan

- **Given** a full-lane implementer that returns `blocked` with `file`
  naming a path outside Files to change
- **When** the implement skill handles it
- **Then** the skill returns `replan` with the reason `<file>: <why>` and
  asks the user nothing
- **And** a second `blocked` for the same file after that replan is shown to
  the user like any other `blocked`; a `blocked` without `file` still asks
  the user
- **And** `implementer.md` no longer says the user decides; it says the plan
  step revises the plan

### IMPLEMENTER-WORDING-AC03: No second way

- **Given** a `patterns` entry that covers the need but does not fit
- **When** the implementer writes code
- **Then** `implementer.md` tells it to return `blocked` with
  `"pattern": "<entry heading>"` and a `reason` saying why it does not fit,
  instead of writing a second way; the skill asks the user, as for any other
  `blocked`

### IMPLEMENTER-WORDING-AC04: Focused tests while coding

- **Given** `implementer.md` step 4
- **When** it says which tests to run while coding
- **Then** it says to run only the test files `specone context` lists for
  its ACs (`trace[].tests`), with the spec's front matter `test` when set,
  else the app's `test`, and no longer says to run the whole suite
- **And** when that command cannot take file paths, or no test file is
  listed, it runs the command once as it is
- **And** `implementer.md` and `test-writer.md` name no Makefile target

### IMPLEMENTER-WORDING-AC05: Turn cap above the tool-call budget

- **Given** every agent file in `plugin/agents/`
- **When** its front matter is read
- **Then** `maxTurns` is 80 (the default `max_tool_calls` of 60 plus 20)

## Constraints and non-goals

- No new agent status. Decision D0027 says a `blocked` result is asked to the
  user; AC02 adds one exception (a full-lane `blocked` naming a file outside
  the plan goes to `replan` once), recorded as a D0027 amendment. Needs the
  owner's approval (D0034).
- The green run and verify already run the whole suite; that stays.
- A project that raises `max_tool_calls` above 60 is not covered; the cap is
  fixed in the agent files.
- Tests check the text only (`plugin/cli/tests/test_skill_*.py`); no paid
  evals. The portable copies are regenerated with `make skills`.
- Changes approved SKILL-IMPLEMENT-AC04 (a `blocked` naming a file outside
  the plan goes to replan, not to the user). The SKILL-IMPLEMENT-AC07 text
  stays; its test asserting `maxTurns: 60` changes to 80. Needs the owner's
  re-approval (D0034); SKILL-IMPLEMENT gets a History line.

## Glossary

- **Quick lane / full lane:** a small change built without a plan step, or a
  larger one built from `design.md`.
- **Files to change lock:** the full-lane rule that the implementer changes
  only the files `design.md` lists for its task.
- **Replan:** the implement step's result that sends the spec back to the
  plan step to revise `design.md`.
- **`patterns` entry:** a "How we ..." item in the app's `patterns.md` that
  names the one helper to reuse.
- **Turn cap (`maxTurns`):** the host's hard limit on an agent's turns;
  `max_tool_calls` is specone's softer budget, at which the agent returns
  `handoff`.

## Open questions

## History

- 2026-12-12: Created from the v0.21.0 plan (owner: "all fixes go into 21"),
  split from SKILL-WORDING after spec review.
