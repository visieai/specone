---
id: SKILL-SPEC-REVIEW
title: /specone:spec review: spec review, approval, reopen, and spec problems in /specone:status
status: draft
owner: akmamun
app: plugin
code: [plugin/agents/spec-reviewer.md, plugin/skills/status/]
tests: [evals/spec-review/, plugin/cli/tests/test_skill_spec_review.py]
depends_on: [SKILL-SPEC, CLI-APPROVE]
last_reviewed: 2026-11-30
---

# /specone:spec review: spec review, approval, reopen, and spec problems in /specone:status

## Purpose

A draft spec is checked before anyone builds from it. A strict
spec-reviewer agent reads the draft and points out ACs that are not
testable or not easy to read, missing edge cases, contradictions and unclear scope. Then a person approves the ACs. When an
approved or finished spec must change, the same flow reopens it and asks
for approval again. `/specone:status` explains each spec problem and its
fix at any time. Writing the draft is in SKILL-SPEC.

## Users and scenarios

- After `/specone:spec` writes a full-lane draft, the spec review runs by itself.
- The user approves the spec, or routes it to a developer for review (D0004).
- `/specone:spec PWRESET` reopens the existing spec PWRESET to change it.
- `/specone:status` lists format problems with their fixes.

## Requirements

- When a full-lane draft is written, the system shall run a read-only spec review in a fresh context.
- When the ACs are ready, the system shall get a human approval before any build work.
- When an existing spec is changed, the system shall clear its approval and ask for approval again.
- When the user runs `/specone:status`, the system shall show the CLI's validation result with each fix and change nothing.

## Acceptance criteria

### SKILL-SPEC-REVIEW-AC01: Spec review

- **Given** a full-lane draft
- **When** the review runs
- **Then** a read-only spec-reviewer agent in a fresh context, started with the model `[models] light` when set, returns findings with suggestions. It checks that each AC is testable and describes behavior a user or caller can see; that edge and failure cases are covered (empty input, permissions, limits, errors); that no AC contradicts another spec or the knowledge base; that the scope is clear, with non-goals stated; and that the spec is readable: plain words, sentences of under 25 words where possible, and domain terms explained in a Glossary (D0024). It prefers one AC per behavior: suggest folding differences between delivery surfaces (such as web chat and WhatsApp), variants or edge cases into an existing AC or Constraints; prefer a stated default in Constraints over a new AC; and flag ACs that describe the same behavior. Each finding is recorded with `specone metrics add <id> --spec-finding <text>` (CLI-METRICS-AC01). specone applies each finding whose suggestion is clear and shows what it changed; it asks the user only the agent's questions and the findings that need the owner's choice; then the spec is validated again.

### SKILL-SPEC-REVIEW-AC02: Approval

- **Given** a reviewed spec
- **When** the user chooses who approves
- **Then** when `reviewers.spec` in `.specone/config.toml` is `self` or `developer`, that route is taken without asking; the user is asked only when it is unset. "self" runs `specone approve <id>`. "developer" writes `review-request.md` next to `spec.md` and leaves the spec in `spec_review`, and `specone status` shows it as waiting for developer review. After "self", the build starts right away in the same run (SKILL-BUILD-AC01). After "developer", the last message is exactly one next step from `specone next --json`, shown as the command the developer runs, without an offer to run it (D0023).

### SKILL-SPEC-REVIEW-AC03: Reopen a spec

- **Given** an existing spec ID
- **When** `/specone:spec <ID>` runs
- **Then** a spec in `approved` to `verifying`, or `blocked`, resumes its build (SKILL-BUILD-AC02); a spec in `spec_review` waiting for a developer is reported and left alone. To change a spec, a spec in `done` moves to `draft`. A spec in `approved`, `planned`, `implementing`, `reviewing` or `verifying` moves to `spec_review`, which clears its approval (CLI-APPROVE-AC02). A spec in `draft` or `spec_review` stays where it is. After the edits, `specone approve` is required again.
- **And** for an ID with no spec, specone says no spec with that ID exists, changes no files, and offers to start a new spec with that ID.
- **And** in every case the last message is exactly one next step from `specone next --json`, with an offer to run it (D0023).

### SKILL-SPEC-REVIEW-AC04: Spec problems in /specone:status

- **Given** a project with specs
- **When** the user runs `/specone:status`
- **Then** it runs `specone validate --require-tests --json` and shows the errors and warnings grouped by spec, each with file, line and its fix (the CLI's `hint`). It changes no files. With no problems, it says so in one line. The last message is exactly one next step from `specone next --json`, with an offer to run it (D0023).

## Constraints and non-goals

- A quick-lane draft skips the spec review (D0017); human approval always applies.
- The spec-reviewer agent never edits files; the skill applies the changes the user accepts.
- An argument that is one word matching the spec ID pattern (D0010), such as `PWRESET`, is read as an ID. Anything else is an idea for SKILL-SPEC.
- AC03 is implemented in SKILL-SPEC's skill folder (`plugin/skills/spec/`), which routes `/specone:spec <ID>`. It is specified and tested here, with the evals in `evals/spec-review/`.
- Clearing the approval on a move to `spec_review` is done by the CLI (CLI-APPROVE-AC02); this spec only checks that the skill makes that move.
- `specone metrics add --spec-finding` is specified in CLI-METRICS-AC01.

## Glossary

- **Product-owner agent:** a reviewer that reads the spec as a strict spec reviewer would. It cannot change files.
- **Fresh context:** the agent starts without the conversation so far, so it does not share the writer's assumptions.

## Open questions

## History

- 2026-11-30: Split out of SKILL-SPEC (old AC05, AC06, AC07) to keep each spec at 7 ACs or fewer.
- 2026-11-30: Revised after product-owner review (findings [26], [41], [43]). The product-owner review also checks readability (D0024).
- 2026-11-30: Fixed cross-spec issues and trimmed (5 to 4 ACs: merged "unknown ID" into the reopen AC; noted that reopen is implemented in SKILL-SPEC's folder; approval ends with one next step).
- 2026-11-30: Final consistency pass (AC01 also checks edge and failure cases, contradictions and scope (brief Stage 2) and records PO findings for metrics; AC02 developer route, AC03 reopen and AC04 /specone:validate end with one next step).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-5-followups.md item 14): AC02 shows the developer's command without an offer to run it.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-7-followups.md item 8): AC02 asks who approves only when `reviewers.spec` is unset.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS sections B.3 and C1)): `/specone:validate` is removed and AC04 moves into `/specone:status` (title, `code:`); AC01 applies clear findings without asking; AC03 resumes the build for an ID in `approved` to `verifying`.
- 2026-12-05: Renamed by owner decision D0046: the `product-owner` agent is now `spec-reviewer` (name only; the state `po_review` and `--po-finding` stay).
- 2026-12-05: Changed by owner approval of `docs/proposals/2026-12-05-fewer-agent-calls.md` item 0: prefer one AC per behavior and reuse ACs or Constraints for delivery-surface differences, variants, defaults and edge cases.
- 2026-12-05: Changed by owner approval of `docs/proposals/2026-12-05-fewer-agent-calls.md` item 5: AC01 the spec-reviewer runs on the light model.
- 2026-12-06: Renamed the state `po_review` to `spec_review` and the metrics kind `po_finding` to `spec_finding` (owner decision D0048), name only.
- 2026-12-06: Changed by owner decision (v0.8.0 eval review: "Build right away"): AC02 after self-approval the build starts right away, as SKILL-BUILD-AC01 says; the one-next-step ending stays for the developer route.
- 2026-12-07: Changed by HUMAN-ONLY (owner-approved, D0051 item 5): AC02 self route: the owner runs `specone approve` (shown as `! specone approve ...`); the skill never runs it.
