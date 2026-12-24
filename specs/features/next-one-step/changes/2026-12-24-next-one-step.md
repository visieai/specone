# Change note: The next step is always one clear step (NEXT-ONE-STEP)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/next-one-step/spec.md`
- Commit range: 3eca7329..HEAD (on v032)
- Review: no findings.

## What changed

v0.32 changed only NEXT-ONE-STEP-AC02's text (consistency pass): it matches WAIVE-ONE-AC06 (help shows no next step) and today's skills. NEXT-ONE-STEP-AC03 is unchanged in text; with OWNER-COMMANDS-AC04, owner steps show `owner_command` (the slash form in Claude Code), with no `! `. No code changed for this spec.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| NEXT-ONE-STEP-AC01 | unchanged | plugin/cli/tests/test_next_one_step.py, plugin/cli/tests/test_skill_help.py |
| NEXT-ONE-STEP-AC02 | changed | plugin/cli/tests/test_next_one_step.py |
| NEXT-ONE-STEP-AC03 | unchanged | plugin/cli/tests/test_next_one_step.py |

## Decisions made during the work

- AC02 amended in the v0.32 consistency pass with the owner's re-approval.
- No waivers and no forced moves.

## Follow-ups

- None.
