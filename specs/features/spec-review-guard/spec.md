---
id: SPEC-REVIEW-GUARD
title: A spec with validation errors cannot enter spec review
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/workflow.py]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: []
last_reviewed: 2026-12-08
---

# A spec with validation errors cannot enter spec review

## Purpose

A new spec starts as a template. Its owner fills it in, then moves it to
`spec_review`, where a reviewer reads it and the owner approves it. Today the
move to `spec_review` is allowed even when the spec still has template lines
or other validation errors; only `specone approve` refuses them. In a pilot
on 2026-12-08 a template-only draft reached `spec_review`. This change
refuses that move while `specone validate` reports an error for the spec, so
review time is never spent on an unfinished draft.

## Users and scenarios

- An agent moves a draft that still has `- **Given** ...` lines to review:
  the move is refused and each error is named, so the agent finishes the
  draft first.
- A complete draft, or a reopened spec, moves to review as before.

## Requirements

- When a spec with validation errors is moved to `spec_review`, the system
  shall refuse the move and name each error.

## Acceptance criteria

### SPEC-REVIEW-GUARD-AC01: A draft with errors stays out of review

- **Given** a spec whose text has at least one validation error, judged as
  in `spec_review` (for example `placeholder_text`)
- **When** `specone state set <ID> spec_review --by <name>` runs
- **Then** it exits 1 with a refusal `validation_errors` that names each
  error's code and message, and the spec's state is unchanged; a spec with no
  text errors (warnings allowed) moves to `spec_review` as before; errors that
  come from the spec's current state do not count: `approval_stale` (this
  move clears it) and `untested_ac` required by a later state (tests are not
  required in `spec_review`)

## Constraints and non-goals

- Only the move into `spec_review` changes, from any state that may move
  there; other moves keep their guards.
- The refusal cannot be forced with `--force`, like the same refusal in
  `specone approve`.
- Warnings (for example `untested_ac` in a new draft) never block the move.
- A spec reopened from a later state is still valid when it moves back to
  `spec_review` (it is edited after the move), so reopening is not affected.
- No new dependency.

## Glossary

- **Spec review**: the state in which a spec is reviewed and waits for the
  owner's approval.

## Open questions

## History

- 2026-12-08: Created (pilot friction, `docs/research/pilot-backend-2026-12-08.md`).
- 2026-12-08: Changed (owner approved): AC01 lets `approval_stale` through, because the move to `spec_review` is what clears it (the reopen path).
- 2026-12-08: Changed (owner approved): AC01 judges the spec as in `spec_review`, so `untested_ac` required by `reviewing` or `verifying` does not block reopening.
- 2026-12-08: Done (quick lane); change note changes/2026-12-08-spec-review-guard.md.
