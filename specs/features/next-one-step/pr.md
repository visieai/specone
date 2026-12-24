feat(NEXT-ONE-STEP): The next step is always one clear step

## What changed

v0.32 changed only NEXT-ONE-STEP-AC02's text (consistency pass): it matches WAIVE-ONE-AC06 (help shows no next step) and today's skills. NEXT-ONE-STEP-AC03 is unchanged in text; with OWNER-COMMANDS-AC04, owner steps show `owner_command` (the slash form in Claude Code), with no `! `. No code changed for this spec.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| NEXT-ONE-STEP-AC01 | An unconfirmed stack is its own single step | plugin/cli/tests/test_next_one_step.py, plugin/cli/tests/test_skill_help.py |
| NEXT-ONE-STEP-AC02 | Skills show the skill, not the raw CLI, for agent steps | plugin/cli/tests/test_next_one_step.py |
| NEXT-ONE-STEP-AC03 | A shown command is whole and runnable | plugin/cli/tests/test_next_one_step.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (last, earlier build) | `make -C ../.. test` | 2 | 2026-12-11T05:39:36Z |
| green (last) | `make -C ../.. test` | 0 | 2026-12-23T17:28:12Z |

No new red run in v0.32: only AC text was amended; WAIVE-ONE and OWNER-COMMANDS built and proved the behavior.

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-next-one-step.md](changes/2026-12-24-next-one-step.md)
