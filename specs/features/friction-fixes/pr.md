feat(FRICTION-FIXES): small fixes from the second backend pilot

## What changed

Trace counts a test once; `next` names the verifying step; the implement skill explains a valid red run when the code under test does not exist yet.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| FRICTION-FIXES-AC01 | A test is counted once | plugin/cli/tests/test_trace.py |
| FRICTION-FIXES-AC02 | The verifying step says what happens next | plugin/cli/tests/test_context.py |
| FRICTION-FIXES-AC03 | The implement skill explains a valid red run | plugin/cli/tests/test_skill_implement.py |

## Red and green

- red: `make -C ../.. test`, exit 2 (expected failures)
- green: `make -C ../.. test`, exit 0
- verify: `make -C ../.. check`, exit 0

## Review

Review: no findings

## Waivers

Waivers: none

## Change note

[changes/2026-12-11-friction-fixes.md](changes/2026-12-11-friction-fixes.md)
