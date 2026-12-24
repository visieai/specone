# Change note: Pipelined task review with a bounded fix loop (REVIEW-LOOP)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/review-loop/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 2 findings; by severity: blocker 0, major 0, minor 1, nit 1; by lens: spec-compliance 2; open 0, fixed 2, waived 0.

## What changed

The task review runs next to the coding of the next task, and the fix loop is bounded. The CLI counts task review rounds (`findings add --task N`) and reports the round limit after 3 re-reviews with an open blocker or major. It refuses a fourth move from `reviewing` back to `implementing` until the owner's answer is recorded. The implement, review and spec skills run the loop and stop at the limit to ask the owner.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| REVIEW-LOOP-AC01 | new | plugin/cli/tests/test_review_loop.py |
| REVIEW-LOOP-AC02 | new | plugin/cli/tests/test_review_loop.py, plugin/cli/tests/test_state_merge.py |
| REVIEW-LOOP-AC03 | new | plugin/cli/tests/test_review_loop.py, plugin/cli/tests/test_skill_agentic.py |
| REVIEW-LOOP-AC04 | new | plugin/cli/tests/test_review_loop.py |

## Decisions made during the work

- Owner decision 2026-12-23: fix loop of at most 3 rounds, then the owner is asked; the CLI counts the rounds.
- Review fixes F1, F2: a damaged `metrics.json` gives the forceable round-limit refusal; cli-json names `task_rounds`.
- Waivers: none. Forced moves: none.

## Follow-ups

- None.
