feat(REVIEW-LOOP): Pipelined task review with a bounded fix loop

## What changed

The task review runs next to the coding of the next task, and the fix loop is bounded. The CLI counts task review rounds (`findings add --task N`) and reports the round limit after 3 re-reviews with an open blocker or major. It refuses a fourth move from `reviewing` back to `implementing` until the owner's answer is recorded. The implement, review and spec skills run the loop and stop at the limit to ask the owner.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| REVIEW-LOOP-AC01 | The CLI counts task review rounds | plugin/cli/tests/test_review_loop.py |
| REVIEW-LOOP-AC02 | The CLI stops the end review loop after 3 rounds | plugin/cli/tests/test_review_loop.py, plugin/cli/tests/test_state_merge.py |
| REVIEW-LOOP-AC03 | The implement step runs the task review loop | plugin/cli/tests/test_review_loop.py, plugin/cli/tests/test_skill_agentic.py |
| REVIEW-LOOP-AC04 | The review and spec steps stop at the limit | plugin/cli/tests/test_review_loop.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=REVIEW-LOOP` | 2 | 2026-12-23T10:25:33Z |
| green | `make -C ../.. test-spec SPEC=REVIEW-LOOP` | 0 | 2026-12-23T10:26:11Z |

## Review

Review: 2 findings; by severity: blocker 0, major 0, minor 1, nit 1; by lens: spec-compliance 2; open 0, fixed 2, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-review-loop.md](changes/2026-12-24-review-loop.md)
