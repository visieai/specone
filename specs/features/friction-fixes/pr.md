feat(FRICTION-FIXES): Small fixes from the second backend pilot

## What changed

For a spec in `verifying`, the next-step reason now follows the step it names, so the text and the JSON of `specone next` agree (AC02 amended after the v0.32 next-step check, in line with WAIVE-ONE). Fixed test-first in this spec.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| FRICTION-FIXES-AC01 | A test is counted once | `plugin/cli/tests/test_trace.py` |
| FRICTION-FIXES-AC02 | The verifying step says what happens next | `plugin/cli/tests/test_context.py` |
| FRICTION-FIXES-AC03 | The implement skill explains a valid red run | `plugin/cli/tests/test_skill_implement.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-23T16:59:28Z |
| green | `make -C ../.. test` | 0 | 2026-12-23T17:02:39Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-friction-fixes.md](changes/2026-12-24-friction-fixes.md)
