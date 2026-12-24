# Change note: Short human commands: git name default and no full CLI path (HUMAN-COMMANDS)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/human-commands/spec.md`
- Commit range: 3eca7329..6844407c
- Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

Amended only in v0.32, no new behavior in this spec. Following WAIVE-ONE, `findings accept` is gone; `findings waive` takes a reason type (`--type`) and several findings, and still takes the name from git (AC01). Owner steps show `owner_command` and never a full CLI path (AC02, also OWNER-COMMANDS-AC04). The behavior was built and tested by WAIVE-ONE and OWNER-COMMANDS.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| HUMAN-COMMANDS-AC01 | changed | `plugin/cli/tests/test_human_commands.py`, `plugin/cli/tests/test_human_only.py`, `plugin/cli/tests/test_skill_review.py` |
| HUMAN-COMMANDS-AC02 | changed | `plugin/cli/tests/test_human_commands.py` |
| HUMAN-COMMANDS-AC03 | unchanged | `plugin/cli/tests/test_context.py`, `plugin/cli/tests/test_human_commands.py`, `plugin/cli/tests/test_skill_build.py` |

## Decisions made during the work

- Waivers: none.

## Follow-ups

- None.
