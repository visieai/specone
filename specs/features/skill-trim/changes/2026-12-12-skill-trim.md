# Change note: A quick build reads less skill text (SKILL-TRIM)

- Type: feature
- Date: 2026-12-12
- Spec: `specs/features/skill-trim/spec.md`
- Commit range: 314840906e0bf80ae4153d35a0f190b9e8f3eabf..HEAD

## What changed

The five route skills (spec, implement, review, verify, done) are 22.7% smaller: 66,914 bytes at v0.19.0, 51,741 now. Full-lane task handling, failure handling, the findings decision text and the change-note details moved into part files in the same skill folder. Each skill says where to read them. Steps, rules and CLI calls are the same.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SKILL-TRIM-AC01 | new | plugin/cli/tests/test_skill_trim.py |
| SKILL-TRIM-AC02 | new | plugin/cli/tests/test_skill_trim.py |

## Decisions made during the work

No waivers and no forced moves.

## Follow-ups

-
