---
id: SKILL-PLAN
title: Plan step: design and task list in design.md
status: draft
owner: akmamun
app: cli
code: [plugin/skills/plan/, plugin/agents/architect.md]
tests: [evals/plan/]
depends_on: [SKILL-SPEC-REVIEW, CLI-WORKFLOW]
last_reviewed: 2026-11-30
---

# Plan step: design and task list in design.md

## Purpose

Before code is written for a full-lane spec, specone writes a short plan in
`design.md`: the approach, the files to change, and a task list that covers
every AC. When the host tool already has a plan for the work, `design.md`
points to it instead of repeating it (D0031). A good plan fits the project as it really is. It uses
the library versions the project actually has, adds no package without the
user's say, and stays as simple as the ACs allow. An architect agent drafts
the plan; the plan skill writes the file.

## Users and scenarios

- The build flow of `/specone:spec` reaches the plan step for an approved full-lane spec.
- The build flow of `/specone:spec` reaches a spec whose plan must change, and the plan is revised.

## Requirements

- When a full-lane spec is approved, the system shall write `design.md` from the template, with tasks that cover every AC.
- When the host tool already has a plan for the work, the system shall point to it instead of writing a second plan.
- When the spec is in the quick lane, the system shall skip the plan (D0017).
- When the plan depends on a library API, the system shall check it against the version in `stack.md`.
- When the plan needs a new package, the system shall stop and ask the user.
- When the plan adds a file, abstraction, layer or option, the system shall name the AC that needs it.
- When a plan passes the CLI plan guard, the system shall move the spec to `planned` without asking and print a summary.

## Acceptance criteria

### SKILL-PLAN-AC01: Plan only when it should run

- **Given** a quick-lane spec, or a full-lane spec in a state other than `approved` or `planned`
- **When** the plan step starts
- **Then** no `design.md` is written. For a quick-lane spec it reports that the quick lane skips planning (D0017). Otherwise it prints the current state and the next command: `/specone:spec <id>` (before approval and after planning alike), or for `done` and `cancelled` the step from `specone next <id>`.

### SKILL-PLAN-AC02: Thin design

- **Given** an approved full-lane spec
- **When** the plan step finishes
- **Then** `design.md` has the template sections Host plan, Approach, Files to change, Stack check, New dependencies and Tasks, and the CLI plan guard passes (every AC ID appears under Tasks). When the host tool already has a plan for this work (found by name, used without a question and named in one line), Host plan gives its path and Tasks maps every AC to the host tasks that serve it, without repeating the host's plan (D0031).
- **And** for a spec in `planned`, or in `implementing` when the build passes an out-of-plan file as the reason (SKILL-IMPLEMENT-AC04), with an existing `design.md` and a stated reason for change, the existing plan is revised for that reason instead of being rewritten from scratch, and the plan guard passes again.

### SKILL-PLAN-AC03: Version check

- **Given** a plan that uses library APIs
- **When** the plan is written
- **Then** each API is listed with the version from `stack.md` and how it was checked. When a version is unknown, or an API cannot be checked for that version, specone reads that version's documentation or asks the user, and never assumes the latest version.

### SKILL-PLAN-AC04: New dependency

- **Given** a plan that needs a package not in the stack
- **When** the plan is written, at any autonomy level
- **Then** specone stops and asks the user to approve it, choose an alternative, or avoid it. The answer is recorded in `design.md`, and nothing is installed.

### SKILL-PLAN-AC05: Simplest design that fits

- **Given** an approved spec and the project's existing code and `architecture.md`
- **When** the plan is written
- **Then** it follows the patterns already used in the project. Every new file, abstraction, layer or configuration option names the AC that needs it, and anything no AC needs is left out (D0021).
- **And** each code task says `reuse: <helper> (<file>:<line>)`, taken from the `patterns` that `specone context` sends or a helper the code already has, or `new pattern: <why>`; the plan never adds a second way to do a thing the patterns name

### SKILL-PLAN-AC06: Plan acceptance

- **Given** a written plan that passes the CLI plan guard, with autonomy `balanced`
- **When** the plan step finishes
- **Then** the spec moves to `planned` without asking, and a summary with the number of tasks and the files to change is printed; with a host plan, the summary also names the host plan it points to.

## Constraints and non-goals

- The architect agent is read-only; the plan skill writes the file.
- Full dependency and conflict gates are Phase 2.
- Phase 1 uses the `balanced` autonomy level only. Asking for plan approval under `strict`, and the `auto` level, are Phase 3 (roadmap: all autonomy levels).

## Glossary

- **Plan guard:** the CLI check that `design.md` exists and every AC ID appears under Tasks before the spec can enter `planned`.
- **Autonomy:** how often specone stops to ask: `strict`, `balanced` (default) or `auto` (D0005).
- **`stack.md`:** the knowledge file that lists the project's languages, frameworks and library versions, each with its source file.

## Open questions

## History

- 2026-11-30: Created in Step 0.4.
- 2026-11-30: Revised after product-owner review (findings [23], [24]). Moved version check, new dependency and simplest design to SKILL-PLAN-DESIGN to stay within 7 ACs; ACs renumbered.
- 2026-11-30: Fixed cross-spec issues and trimmed (SKILL-PLAN 6 + SKILL-PLAN-DESIGN 3 = 9 to 6 ACs: merged SKILL-PLAN-DESIGN back in, which also moves `plugin/agents/architect.md` here and removes the inverted dependency; merged wrong state with quick-lane skip, revise with complete design, and the two autonomy ACs).
- 2026-11-30: Final consistency pass (AC06 keeps only the `balanced` behavior; other autonomy levels are Phase 3).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Changed by the approved cleanup proposal (item 21).
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-6-followups.md item 38): AC02 revises the plan in `implementing` when `/specone:build` passes the reason.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS sections B, C1 and C5)): AC01 names `/specone:spec` as the next command; AC02 uses a matching host plan without a question; AC05 each task says `reuse:` or `new pattern:`.
- 2026-12-02: Prose only, no AC text changed (owner plan 2026-12-02 (PROGRESS section B.3)): names the build flow of `/specone:spec` and `/specone:security` instead of the removed `/specone:build` and the old `/specone:secure`.
- 2026-12-22: Changed by CLEAR-QUESTIONS (AC03's question to the user ends with `Recommended:`); AC text unchanged.
- 2026-12-23: SKILL-PLAN-AC01 updated to today's behavior before baseline approval: for a `done` or `cancelled` spec the plan step names the step from `specone next <id>`, not `/specone:spec <id>`.
