# Change note: The owner's steps are slash commands too (OWNER-COMMANDS)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/owner-commands/spec.md`
- Commit range: 3eca732..HEAD (on v032)
- Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

- Amended only in v0.32: AC01 covers specs whose only record is a baseline approval (LEGACY-BASELINE) and an owner `waive <advisory ID> <reason>` that runs `specone audit waive` (WAIVER-HUMAN).
- AC01 to AC04: one waive command with a reason type that takes several findings; the owner accept command and skill are removed (WAIVE-ONE).
- A test covers `owner approve --baseline` end to end.
- No behavior change in this spec in v0.32: the AC text was amended by later specs, whose own red and green runs prove the behavior; this spec got a green rebuild and a clean end review.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| OWNER-COMMANDS-AC01 | changed | plugin/cli/tests/test_owner_commands_cli.py |
| OWNER-COMMANDS-AC02 | changed | plugin/cli/tests/test_approve_no_id.py, plugin/cli/tests/test_human_commands.py, plugin/cli/tests/test_human_next_step.py, plugin/cli/tests/test_owner_commands_cli.py, plugin/cli/tests/test_owner_commands_skills.py, plugin/cli/tests/test_plugin_files.py, plugin/cli/tests/test_skill_agentic.py, plugin/cli/tests/test_tool_check.py, plugin/cli/tests/test_tools.py, plugin/cli/tests/test_waiver_human.py |
| OWNER-COMMANDS-AC03 | changed | plugin/cli/tests/test_approve_by_default.py, plugin/cli/tests/test_approve_no_id.py, plugin/cli/tests/test_context.py, plugin/cli/tests/test_owner_commands_cli.py, plugin/cli/tests/test_skill_help.py |
| OWNER-COMMANDS-AC04 | changed | plugin/cli/tests/test_approve_pr.py, plugin/cli/tests/test_human_commands.py, plugin/cli/tests/test_human_next_step.py, plugin/cli/tests/test_human_only.py, plugin/cli/tests/test_next_one_step.py, plugin/cli/tests/test_owner_commands_cli.py, plugin/cli/tests/test_owner_commands_skills.py, plugin/cli/tests/test_plugin_files.py, plugin/cli/tests/test_skill_fix.py, plugin/cli/tests/test_skill_review.py, plugin/cli/tests/test_skill_spec_review.py |

## Decisions made during the work

- LEGACY-BASELINE, WAIVER-HUMAN and WAIVE-ONE amended these ACs (owner approvals, D0034).
- No waivers and no forced moves.

## Follow-ups

- None.
