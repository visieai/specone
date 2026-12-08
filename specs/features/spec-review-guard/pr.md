feat(SPEC-REVIEW-GUARD): A spec with validation errors cannot enter spec review

## What changed

`specone state set <ID> spec_review` now refuses while the spec's text has a
validation error (for example template lines left in), naming each error; it
cannot be forced. The spec is judged as it will be in `spec_review`:
`approval_stale` and `untested_ac`, which come from its current state, never
refuse, so reopening still works from any state. Found in the backend pilot.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SPEC-REVIEW-GUARD-AC01 | A draft with errors stays out of review | `plugin/cli/tests/test_spec_review_guard.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 (failures) | 2026-12-08T14:16:56Z |
| green | `make -C ../.. test` | 0 (1611 + 981 passed) | 2026-12-08T14:22:19Z |

AC01 was changed twice with the owner's re-approval (approval_stale, then
"judge as in spec_review"); each change has its own red and green.

## Review

Review: no findings (spec-compliance and security). Verify: `make -C ../..
check` and the spec's test passed; `specone validate --require-tests`: 0
errors.

## Waivers

Waivers: none

## Change note

[changes/2026-12-08-spec-review-guard.md](changes/2026-12-08-spec-review-guard.md)
