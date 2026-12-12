feat(SKILL-TRIM): A quick build reads less skill text

## What changed

The five route skills are 22.7% smaller (66,914 bytes at v0.19.0, 51,741 now). Full-lane and failure-only text moved into part files read at the step that needs it; behaviour is unchanged. A test fails when the route grows more than 10% above the new size.

## Acceptance criteria

| AC ID | Title | Test files |
|---|---|---|
| SKILL-TRIM-AC01 | The quick-lane route reads at least 20% less | plugin/cli/tests/test_skill_trim.py |
| SKILL-TRIM-AC02 | Moved text is still read when it is needed | plugin/cli/tests/test_skill_trim.py |

## Red and green

- red: `make -C ../.. test`, exit 2
- green: `make -C ../.. test`, exit 0 (2916 tests OK)

## Review

Review: no findings

## Waivers

Waivers: none

## Change note

[2026-12-12-skill-trim](changes/2026-12-12-skill-trim.md)
