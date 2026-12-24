# Change note: Every command shown to the user has one form per tool; fewer repeated calls (COMMAND-CONSISTENCY)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/command-consistency/spec.md`
- Commit range: 3eca73295cf46909e9ec878e321dbef74493eb08..HEAD
- Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

- v0.32 changes only; the earlier change is in `changes/2026-12-22-command-consistency.md`.
- AC01 (WAIVE-ONE): `/specone:help` lists commands only; the next step comes from `/specone:status`.
- AC04: the help skill's command groups are in step 3, and the AC text matches WAIVE-ONE (`findings accept` removed; `waive` takes `--type` and several findings).
- `next` and refusal hints drop the optional `--by <name>` placeholder, so the shown commands run as typed.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| COMMAND-CONSISTENCY-AC01 Help ends with one Next line | changed | `evals/help/02-first-line-next.toml`, `evals/help/04-returning-user.toml`, `plugin/cli/tests/test_command_consistency_skills.py`, `plugin/cli/tests/test_skill_help.py` |
| COMMAND-CONSISTENCY-AC02 One skill name per tool | unchanged | `plugin/cli/tests/test_command_consistency_cli.py`, `plugin/cli/tests/test_command_consistency_skills.py`, `plugin/cli/tests/test_init.py` |
| COMMAND-CONSISTENCY-AC03 CLI messages name the step the user takes | unchanged | `plugin/cli/tests/test_adopt.py`, `plugin/cli/tests/test_command_consistency_cli.py`, `plugin/cli/tests/test_human_next_step.py`, `plugin/cli/tests/test_simple_next.py` |
| COMMAND-CONSISTENCY-AC04 CLI help and docs agree | changed | `plugin/cli/tests/test_cli_core.py`, `plugin/cli/tests/test_command_consistency_cli.py`, `plugin/cli/tests/test_command_consistency_skills.py` |
| COMMAND-CONSISTENCY-AC05 Skills make no repeated CLI calls | unchanged | `plugin/cli/tests/test_command_consistency_cli.py`, `plugin/cli/tests/test_command_consistency_skills.py`, `plugin/cli/tests/test_context_trim.py`, `plugin/cli/tests/test_host_superpowers.py`, `plugin/cli/tests/test_skill_build.py`, `plugin/cli/tests/test_skill_done.py` |

## Decisions made during the work

- AC01 and AC04 amended (WAIVE-ONE and the v0.32 consistency pass, 2026-12-23); owner re-approval.
- End review F1 (nit, help step number in AC04) fixed.
- No waived findings and no forced moves.

## Follow-ups

- None.
