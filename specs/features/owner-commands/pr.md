feat(OWNER-COMMANDS): The owner's steps are slash commands too

## What changed

- Amended only in v0.32: AC01 covers specs whose only record is a baseline approval (LEGACY-BASELINE) and an owner `waive <advisory ID> <reason>` that runs `specone audit waive` (WAIVER-HUMAN).
- AC01 to AC04: one waive command with a reason type that takes several findings; the owner accept command and skill are removed (WAIVE-ONE).
- A test covers `owner approve --baseline` end to end.
- No behavior change in this spec in v0.32: the AC text was amended by later specs, whose own red and green runs prove the behavior; this spec got a green rebuild and a clean end review.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| OWNER-COMMANDS-AC01 | specone owner runs the owner's words safely | plugin/cli/tests/test_owner_commands_cli.py |
| OWNER-COMMANDS-AC02 | Three owner skills only a person can start | plugin/cli/tests/test_approve_no_id.py, plugin/cli/tests/test_human_commands.py, plugin/cli/tests/test_human_next_step.py, plugin/cli/tests/test_owner_commands_cli.py, plugin/cli/tests/test_owner_commands_skills.py, plugin/cli/tests/test_plugin_files.py, plugin/cli/tests/test_skill_agentic.py, plugin/cli/tests/test_tool_check.py, plugin/cli/tests/test_tools.py, plugin/cli/tests/test_waiver_human.py |
| OWNER-COMMANDS-AC03 | next names the slash command for owner steps | plugin/cli/tests/test_approve_by_default.py, plugin/cli/tests/test_approve_no_id.py, plugin/cli/tests/test_context.py, plugin/cli/tests/test_owner_commands_cli.py, plugin/cli/tests/test_skill_help.py |
| OWNER-COMMANDS-AC04 | One form in Claude Code | plugin/cli/tests/test_approve_pr.py, plugin/cli/tests/test_human_commands.py, plugin/cli/tests/test_human_next_step.py, plugin/cli/tests/test_human_only.py, plugin/cli/tests/test_next_one_step.py, plugin/cli/tests/test_owner_commands_cli.py, plugin/cli/tests/test_owner_commands_skills.py, plugin/cli/tests/test_plugin_files.py, plugin/cli/tests/test_skill_fix.py, plugin/cli/tests/test_skill_review.py, plugin/cli/tests/test_skill_spec_review.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | none in v0.32 (amended AC text only) | | |
| green (last) | `make -C ../.. test-spec SPEC=OWNER-COMMANDS` | 0 | 2026-12-23T16:55:50Z |

Verify: `make -C ../.. check` passed (exit 0) at 2026-12-24T00:45:07Z.

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-owner-commands.md](changes/2026-12-24-owner-commands.md)
