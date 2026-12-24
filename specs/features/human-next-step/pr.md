feat(HUMAN-NEXT-STEP): A human step is shown as one copy-ready command

## What changed

Amended in v0.32, with one fix. AC02 (consistency pass): help shows no next step (WAIVE-ONE-AC06). AC04 (final audit): help never runs `specone next`, so its full-path sentence names `specone` for a command shown to the user instead of the `cli_command` from `specone next`. The help skill text was fixed test-first.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| HUMAN-NEXT-STEP-AC01 | next shows only the human's command for a human step | plugin/cli/tests/test_human_next_step.py |
| HUMAN-NEXT-STEP-AC02 | Skills show the human the command specone gives | plugin/cli/tests/test_human_next_step.py |
| HUMAN-NEXT-STEP-AC03 | Every reply ends with one next step | plugin/cli/tests/test_human_next_step.py |
| HUMAN-NEXT-STEP-AC04 | The full CLI path is only for the agent's own commands | plugin/cli/tests/test_human_next_step.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-21T18:28:16Z |
| green | `make -C ../.. test` | 0 | 2026-12-23T18:05:47Z |

## Review

Review: 4 findings; by severity: blocker 0, major 0, minor 1, nit 3; by lens: spec-compliance 4; open 0, fixed 4, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-human-next-step.md](changes/2026-12-24-human-next-step.md)
