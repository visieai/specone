feat(NEXT-ONE-STEP): the next step is always one clear step

## What changed

An unconfirmed `stack.md` is now its own single `init` step in `specone next`. Skills show the skill `command` for agent steps and `cli_command` only for human-only steps, whole on one line in a code span, with exactly one `Next:` line.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| NEXT-ONE-STEP-AC01 | An unconfirmed stack is its own single step | `plugin/cli/tests/test_next_one_step.py` |
| NEXT-ONE-STEP-AC02 | Skills show the skill, not the raw CLI, for agent steps | `plugin/cli/tests/test_next_one_step.py` |
| NEXT-ONE-STEP-AC03 | A shown command is whole and runnable | `plugin/cli/tests/test_next_one_step.py` |

## Red and green

- red: `make -C ../.. test`, exit 2 (2026-12-11T05:39:36Z)
- green: `make -C ../.. test`, exit 0 (2026-12-11T06:40:20Z)

## Review

Review: no findings

## Waivers

Waivers: none

## Change note

[changes/2026-12-11-next-one-step.md](changes/2026-12-11-next-one-step.md)
