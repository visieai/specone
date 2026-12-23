---
id: SKILL-SPEC
title: /specone:spec: turn an idea into a draft spec
status: draft
owner: akmamun
app: cli
code: [plugin/skills/spec/]
tests: [evals/spec/]
depends_on: [PLUGIN-BASE, CLI-VALIDATE, CLI-WORKFLOW, CLI-METRICS]
last_reviewed: 2026-11-30
---

# /specone:spec: turn an idea into a draft spec

## Purpose

A developer types an idea in plain words. specone asks only the questions it
needs, or offers a few options when the user is still exploring. Then it
writes a draft spec with testable acceptance criteria (ACs). The draft
passes `specone validate` and gets a lane. Review, approval and
reopening a spec are in SKILL-SPEC-REVIEW; the build that follows the
approval is in SKILL-BUILD (owner plan 2026-12-02, section B).

## Users and scenarios

- `/specone:spec Users can reset their password by email`: a clear idea, so specone writes the spec with few or no questions.
- `/specone:spec Add export`: a vague idea, so specone asks what is missing first.
- `/specone:spec brainstorm: let users share reports`: the user is still exploring, so specone offers options first.

## Requirements

- When the idea lacks facts the template needs, the system shall ask questions, each with a suggested answer.
- When questions do not depend on each other, the system shall ask them together, up to 4 at once (D0023).
- When the user wants to brainstorm, the system shall offer 2 or 3 options with trade-offs and a recommendation before writing the spec (D0024).
- When the draft is written, the system shall validate it with the CLI and fix format problems itself.
- When the draft is written, the system shall pick a lane, warn when the spec is too large, and go on to review and approval.

## Acceptance criteria

### SKILL-SPEC-AC01: Questions only when needed

- **Given** the eval fixture idea "Add export", which names no format, no user and no trigger
- **When** `/specone:spec Add export` runs
- **Then** at least one question is asked before `spec.md` is written. Each question has a suggested answer. Independent questions are asked together, up to 4 in one message; a question that depends on an earlier answer comes after it (D0023). Each question is recorded with `specone metrics add <id> --question -` (the text on stdin).
- **And** for an eval fixture idea where every template field can be answered from the idea and the knowledge base, `spec.md` is written after at most one question.

### SKILL-SPEC-AC02: Brainstorm mode

- **Given** the eval fixture idea "brainstorm: let users share reports", where the user asks to brainstorm
- **When** `/specone:spec` runs
- **Then** before `spec.md` is written, specone shows 2 or 3 options. Each option lists its trade-offs, and exactly one is marked as the recommendation. After the user picks or mixes options, `spec.md` is written from that choice, and each rejected option is listed under Constraints and non-goals with the reason.

### SKILL-SPEC-AC03: Knowledge used

- **Given** a project with product, stack and domain knowledge files
- **When** the spec is drafted
- **Then** the draft uses the terms and facts in those files. Anything in the idea that contradicts them is shown to the user with the knowledge file name, and is not silently kept.

### SKILL-SPEC-AC04: Valid draft

- **Given** a new idea
- **When** drafting finishes
- **Then** the spec was created with `specone new <ID> --title - --app <app>` (the title on stdin, CLI-WORKFLOW-AC01), it has one AC per behaviour (differences between channels, variants or edge cases of the same behaviour go under that AC or into Constraints), `specone validate <id>` reports no errors, anything still unknown is listed under Open questions, and the spec is moved to `spec_review` through the CLI.

### SKILL-SPEC-AC05: Lane, size and next step

- **Given** a drafted spec
- **When** the lane is proposed
- **Then** specone names the lane it picks and each `[quick]` limit (D0017) with its value, and runs `specone lane <id> <lane>` for it without a question (the owner sees the lane at approval and can change it there). If the draft has more than `size.max_acs` ACs, more than `size.max_estimated_files` estimated files, or more than `size.max_apps` apps, specone names each exceeded limit with its value and suggests splitting by hand; approval is still possible. When the run stops before approval, the last message is exactly one next step from `specone next --json`, with an offer to run it (D0023); a human-only step (approve, developer review, a waive) is only shown, never offered.

## Constraints and non-goals

- Interviewing happens in the main session, never in a subagent (brief section 4).
- The spec part never writes code or tests; after approval the build steps do (SKILL-BUILD).
- Asking one question per message (the kickoff rule) is replaced by batching independent questions (D0023).
- For a rough idea that names a goal but no approach, specone goes straight to brainstorm mode (owner plan 2026-12-02, C1: no extra question).
- `specone metrics add` is specified in CLI-METRICS-AC01.
- AC ID format is checked by `specone validate` (CLI-VALIDATE), not tested again here.
- This skill folder also routes `/specone:spec <ID>` (reopen); that behavior is specified and tested in SKILL-SPEC-REVIEW-AC03.

## Glossary

- **AC (acceptance criterion):** one behavior the finished feature must show, written as Given, When and Then lines.
- **Lane:** how much process a spec goes through. `full` is the default; `quick` is for small changes (D0017).
- **Knowledge base:** files under `.specone/knowledge/` that describe the product, the stack and the domain.
- **Eval fixture:** a fixed example input used by the automated skill tests in `evals/`.

## Open questions

## History

- 2026-11-30: Created in Step 0.4.
- 2026-11-30: Revised after product-owner review (findings [25], [27], [41], [42], [43]). Added brainstorm mode (D0024) and question batching (D0023). Moved product-owner review, approval, reopen and `/specone:validate` to SKILL-SPEC-REVIEW to stay within 7 ACs; ACs renumbered.
- 2026-11-30: Open question resolved: specone offers brainstorm mode in one line for a rough idea, and the user can decline (now a Constraints line).
- 2026-11-30: Fixed cross-spec issues and trimmed (7 to 5 ACs: merged "no needless questions" into AC01 and "too large" into the lane AC; the next-step rule now applies to every run, not only brainstorm; added CLI-METRICS to depends_on for `specone metrics add`; dropped the AC ID format check, which CLI-VALIDATE owns).
- 2026-11-30: Final consistency pass (AC04 creates the spec with `specone new` and moves it to `po_review`).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Changed by the approved cleanup proposal (item 19).
- 2026-12-01: Changed by the approved cleanup proposal (item 20).
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS sections B and C1)): AC05 picks the lane without a question and the next step comes only when the run stops before approval; a rough idea goes straight to brainstorm (Constraints); Purpose names the build that follows.
- 2026-12-05: Changed by owner approval of `docs/proposals/2026-12-05-fewer-agent-calls.md` item 0: AC04 the draft has one AC per behaviour.
- 2026-12-06: Renamed the state `po_review` to `spec_review` and the metrics kind `po_finding` to `spec_finding` (owner decision D0048), name only.
- 2026-12-11: Front matter `app: plugin` (not an app in `.specone/config.toml`, warning `app_unknown`) changed to `app: cli`, which owns the skill text and its tests (front matter only, no AC change). The other `app: plugin` specs are unchanged.
- 2026-12-22: Amended by FLOW-SHIP-AC02: after a spec reaches done, the spec and fix skills ask to push and open the PR and run `specone pr <ID>` only on yes. AC text unchanged. No AC changed.
- 2026-12-22: Changed by CLEAR-QUESTIONS (AC01 questions use the picker or lettered form and end with `Recommended:`, not `Suggested:`); AC text unchanged.
- 2026-12-23: SKILL-SPEC-AC01 and SKILL-SPEC-AC04 updated to today's behavior before baseline approval: question and title text go on stdin (`--question -`, `--title - --app <app>`, SKILL-WORDING).
- 2026-12-23: SKILL-SPEC-AC05 updated to today's behavior before baseline approval: a human-only next step (such as the owner's approval) is only shown, never offered to run (HUMAN-ONLY).
