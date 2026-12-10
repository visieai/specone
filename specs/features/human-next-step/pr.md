feat(HUMAN-NEXT-STEP): a human step is shown as one copy-ready command

## What changed

`specone next` prints one `you run:` line for human-only steps; skills show the human the exact `cli_command` and end each reply with `Next:`.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| HUMAN-NEXT-STEP-AC01 | next shows only the human's command for a human step | plugin/cli/tests/test_human_next_step.py |
| HUMAN-NEXT-STEP-AC02 | Skills show the human the command specone gives | plugin/cli/tests/test_human_next_step.py |
| HUMAN-NEXT-STEP-AC03 | Every reply ends with one next step | plugin/cli/tests/test_human_next_step.py |

## Red and green

Red: make -C ../.. test, exit 2. Green: make -C ../.. test, exit 0. Verify: make -C ../.. check, exit 0.

## Review

Review: no findings

## Waivers

Waivers: none

## Change note

[changes/2026-12-10-human-next-step.md](changes/2026-12-10-human-next-step.md)
