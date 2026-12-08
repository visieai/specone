# Change note: A spec with validation errors cannot enter spec review (SPEC-REVIEW-GUARD)

- Type: feature
- Date: 2026-12-08
- Spec: `specs/features/spec-review-guard/spec.md`
- Commit range: 9305231..HEAD

## What changed

`specone state set <ID> spec_review` now refuses while the spec's text has a
validation error (for example template lines left in), with one
`validation_errors` refusal per error; it cannot be forced. The spec is judged
as it will be in `spec_review`: `approval_stale` and `untested_ac`, which come
from the spec's current state, never refuse, so reopening still works from
any state.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SPEC-REVIEW-GUARD-AC01 | new | `plugin/cli/tests/test_spec_review_guard.py` |

## Decisions made during the work

- AC01 was changed twice with the owner's re-approval: first to let
  `approval_stale` through (the move clears it), then to judge the spec as
  in `spec_review` (so `untested_ac` required by later states does not block
  reopening). Both came from failing existing tests, before any release.
- No waivers and no forced moves.

## Follow-ups

- None.
