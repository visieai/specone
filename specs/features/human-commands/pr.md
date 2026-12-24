feat(HUMAN-COMMANDS): Short human commands: git name default and no full CLI path

## What changed

Amended only in v0.32, no new behavior in this spec. Following WAIVE-ONE, `findings accept` is gone; `findings waive` takes a reason type (`--type`) and several findings, and still takes the name from git (AC01). Owner steps show `owner_command` and never a full CLI path (AC02, also OWNER-COMMANDS-AC04). The behavior was built and tested by WAIVE-ONE and OWNER-COMMANDS.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| HUMAN-COMMANDS-AC01 | waive and accept take the name from git | `plugin/cli/tests/test_human_commands.py`, `plugin/cli/tests/test_human_only.py`, `plugin/cli/tests/test_skill_review.py` |
| HUMAN-COMMANDS-AC02 | Skills never show a full CLI path to the human | `plugin/cli/tests/test_human_commands.py` |
| HUMAN-COMMANDS-AC03 | A cancelled spec names the next step | `plugin/cli/tests/test_context.py`, `plugin/cli/tests/test_human_commands.py`, `plugin/cli/tests/test_skill_build.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-21T00:46:14Z |
| green | `make -C ../.. test-spec SPEC=HUMAN-COMMANDS` | 0 | 2026-12-23T16:55:12Z |

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-human-commands.md](changes/2026-12-24-human-commands.md)
