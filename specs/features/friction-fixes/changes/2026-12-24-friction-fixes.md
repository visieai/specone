# Change note: Small fixes from the second backend pilot (FRICTION-FIXES)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/friction-fixes/spec.md`
- Commit range: 3eca7329..6844407c
- Review: no findings.

## What changed

For a spec in `verifying`, the next-step reason now follows the step it names, so the text and the JSON of `specone next` agree (AC02 amended after the v0.32 next-step check, in line with WAIVE-ONE). Fixed test-first in this spec.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| FRICTION-FIXES-AC01 | unchanged | `plugin/cli/tests/test_trace.py` |
| FRICTION-FIXES-AC02 | changed | `plugin/cli/tests/test_context.py` |
| FRICTION-FIXES-AC03 | unchanged | `plugin/cli/tests/test_skill_implement.py` |

## Decisions made during the work

- Waivers: none.

## Follow-ups

- None.
