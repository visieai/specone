feat(COMMAND-CONSISTENCY): Every command shown to the user has one form per tool; fewer repeated calls

## What changed

- v0.32 changes only; the earlier change is in `changes/2026-12-22-command-consistency.md`.
- AC01 (WAIVE-ONE): `/specone:help` lists commands only; the next step comes from `/specone:status`.
- AC04: the help skill's command groups are in step 3, and the AC text matches WAIVE-ONE (`findings accept` removed; `waive` takes `--type` and several findings).
- `next` and refusal hints drop the optional `--by <name>` placeholder, so the shown commands run as typed.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| COMMAND-CONSISTENCY-AC01 | Help ends with one Next line | evals/help/02-first-line-next.toml, evals/help/04-returning-user.toml, plugin/cli/tests/test_command_consistency_skills.py, plugin/cli/tests/test_skill_help.py |
| COMMAND-CONSISTENCY-AC02 | One skill name per tool | plugin/cli/tests/test_command_consistency_cli.py, plugin/cli/tests/test_command_consistency_skills.py, plugin/cli/tests/test_init.py |
| COMMAND-CONSISTENCY-AC03 | CLI messages name the step the user takes | plugin/cli/tests/test_adopt.py, plugin/cli/tests/test_command_consistency_cli.py, plugin/cli/tests/test_human_next_step.py, plugin/cli/tests/test_simple_next.py |
| COMMAND-CONSISTENCY-AC04 | CLI help and docs agree | plugin/cli/tests/test_cli_core.py, plugin/cli/tests/test_command_consistency_cli.py, plugin/cli/tests/test_command_consistency_skills.py |
| COMMAND-CONSISTENCY-AC05 | Skills make no repeated CLI calls | plugin/cli/tests/test_command_consistency_cli.py, plugin/cli/tests/test_command_consistency_skills.py, plugin/cli/tests/test_context_trim.py, plugin/cli/tests/test_host_superpowers.py, plugin/cli/tests/test_skill_build.py, plugin/cli/tests/test_skill_done.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test` | 2 | 2026-12-22T00:41:06Z |
| green (last) | `make -C ../.. test-spec SPEC=COMMAND-CONSISTENCY` | 0 | 2026-12-23T18:09:00Z |

Verify: `make -C ../.. check` passed (exit 0).

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-command-consistency.md](changes/2026-12-24-command-consistency.md)
