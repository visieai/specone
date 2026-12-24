feat(WAIVE-ONE): One waive command with a reason type; help lists commands only

## What changed

- One `/specone:waive` with a reason type (`false-positive`, `accepted-risk`, `wont-fix`) and a reason, for one or several findings; the type is shown everywhere.
- `/specone:accept`, `findings accept` and `owner accept` are removed with a clear message; old accepted findings load as `accepted-risk` waivers.
- `/specone:help` lists commands only; `/specone:status` keeps the next step.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| WAIVE-ONE-AC01 | A waiver has a reason type and may cover several findings | plugin/cli/tests/test_fast_start.py, plugin/cli/tests/test_owner_commands_cli.py, plugin/cli/tests/test_waive_one.py |
| WAIVE-ONE-AC02 | The type is shown wherever a waiver is shown | plugin/cli/tests/test_metrics_baseline.py, plugin/cli/tests/test_waive_one.py |
| WAIVE-ONE-AC03 | accept is removed with a clear message | plugin/cli/tests/test_command_consistency_cli.py, plugin/cli/tests/test_human_commands.py, plugin/cli/tests/test_skill_review.py, plugin/cli/tests/test_waive_one.py |
| WAIVE-ONE-AC04 | Old accepted findings load as accepted-risk waivers | plugin/cli/tests/test_finding_same_as.py, plugin/cli/tests/test_flow_ship.py, plugin/cli/tests/test_metrics_baseline.py, plugin/cli/tests/test_skill_wording.py, plugin/cli/tests/test_waive_one.py |
| WAIVE-ONE-AC05 | Skills and docs name one waive command with three types | plugin/cli/tests/test_clear_questions.py, plugin/cli/tests/test_skill_review.py, plugin/cli/tests/test_waive_one.py |
| WAIVE-ONE-AC06 | help lists commands; status keeps the next step | evals/help/01-not-initialized.toml, evals/help/02-first-line-next.toml, evals/help/04-returning-user.toml, plugin/cli/tests/test_command_consistency_skills.py, plugin/cli/tests/test_fix_batch_two.py, plugin/cli/tests/test_guard_gaps.py, plugin/cli/tests/test_human_next_step.py, plugin/cli/tests/test_next_hint.py, plugin/cli/tests/test_owner_commands_skills.py, plugin/cli/tests/test_skill_help.py, plugin/cli/tests/test_update_notice_skills.py, plugin/cli/tests/test_waive_one.py |
| WAIVE-ONE-AC07 | The guard still refuses the old command | plugin/cli/tests/test_owner_commands_cli.py, plugin/cli/tests/test_waive_one.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=WAIVE-ONE` (in `plugin/cli`) | 2 | 2026-12-23T16:10:36Z |
| green | `make -C ../.. test-spec SPEC=WAIVE-ONE` (in `plugin/cli`) | 0 | 2026-12-23T17:06:27Z |

## Review

Review: 4 findings; by severity: blocker 0, major 1, minor 3, nit 0; by lens: spec-compliance 4; open 2, fixed 2, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-waive-one.md](changes/2026-12-24-waive-one.md)
