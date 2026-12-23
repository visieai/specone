---
id: SKILL-HELP
title: /specone:help: what to do now, without overwhelming
status: draft
owner: akmamun
app: cli
code: [plugin/skills/help/]
tests: [evals/help/]
depends_on: [CLI-CONTEXT, PLUGIN-BASE]
last_reviewed: 2026-11-30
---

# /specone:help: what to do now, without overwhelming

## Purpose

New users should never need to learn the command list. Help looks at the project and says what to do next, showing only the few commands that matter, by use case (D0023, D0032).

## Users and scenarios

- A new user types `/specone:help` in a project without specone.
- A user returns after a week and types `/specone:help`.

## Requirements

- When help is requested, the system shall start with the next step for this project.
- When listing commands, the system shall show only the main commands unless asked for all.

## Acceptance criteria

### SKILL-HELP-AC01: Starts with what to do now

- **Given** any project
- **When** the user runs `/specone:help`
- **Then** it lists the commands (SKILL-HELP-AC02) with no next step and no `Next:` line (WAIVE-ONE-AC06); in a project without specone, it first explains specone in two sentences as the proof layer for spec-driven development (D0031, `docs/USE_CASES.md`) and says `/specone:spec <idea>` sets specone up on first use

### SKILL-HELP-AC02: Main commands only, more on request

- **Given** an initialized project
- **When** the user runs `/specone:help`, and then `/specone:help all`
- **Then** the first lists only the main commands, one line each with its use case: `/specone:spec` (idea to done, and resume by ID), `/specone:fix`, `/specone:status` and `/specone:security`, and no internal step names (plan, implement, review, verify, done) and no removed command (`build`, `validate`, `superpowers-check`); the second also lists `/specone:init`, marked as advanced, and `specone adopt` then `specone validate --require-tests` to prove Spec Kit or Superpowers output

## Constraints and non-goals

- Help output fits on one screen (at most 20 lines).
- The SKILL.md field rules are checked by PLUGIN-BASE-AC03, so this spec has no unit test of its own.

## Open questions

## History

- 2026-11-30: Fixed cross-spec issues and trimmed (4 to 2 ACs: merged "not initialized" into the first-line AC and "everything on request" into the main-commands AC; dropped Phase 2 commands from the Phase 1 list; removed the shared unit-test file owned by PLUGIN-BASE).
- 2026-11-30: Created in Step 0.4.
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Changed by the approved cleanup proposal (item 24).
- 2026-12-01: Changed by the approved cleanup proposal (item 25).
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-6-followups.md items 26 and 34): AC02 names the adopt-then-validate line that works today and lists `/specone:superpowers-check` when Superpowers plans exist.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS section B.1 and B.3)): AC01 suggests `/specone:spec` in a project without specone; AC02 lists only the B.1 commands (`spec`, `fix`, `status`, `security`), with `init` and the adopt line under `all`.
- 2026-12-22: Amended by COMMAND-CONSISTENCY-AC01 (owner approval of COMMAND-CONSISTENCY): help's first line is the `specone next` reason with no `Next:` prefix, and the reply ends with one `Next:` line holding only the step (`/specone:spec <idea>` when not set up; none on a CLI error); `/specone:help all` lists `/specone:init` in Claude Code too; the adopt line names `specone adopt` without a launcher path. AC text unchanged.
- 2026-12-23: SKILL-HELP-AC01 amended: WAIVE-ONE: help lists commands only; the next step is shown by /specone:status
