feat(NO-BEHAVIOR-CHANGE): A fix with no behavior change waives only the red/green guard

## What changed

- AC03 amended: a spec-scoped green run satisfies `--no-behavior-change`, as the red/green guard counts it; the refusal names the skills' testrun command.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| NO-BEHAVIOR-CHANGE-AC01 | Only the red/green guard is waived | plugin/cli/tests/test_no_behavior_change.py |
| NO-BEHAVIOR-CHANGE-AC02 | Other refusals still apply | plugin/cli/tests/test_no_behavior_change.py |
| NO-BEHAVIOR-CHANGE-AC03 | A passing green run is still needed | plugin/cli/tests/test_no_behavior_change.py |
| NO-BEHAVIOR-CHANGE-AC04 | The flag is checked | plugin/cli/tests/test_no_behavior_change.py |
| NO-BEHAVIOR-CHANGE-AC05 | Fix steps use it | plugin/cli/tests/test_no_behavior_change.py, plugin/cli/tests/test_skill_verify.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `PYTHONPATH=src python3 -m unittest tests.test_no_behavior_change` (in `plugin/cli`) | 1 | 2026-12-07T10:52:53Z |
| green | `make -C ../.. test-spec SPEC=NO-BEHAVIOR-CHANGE` (in `plugin/cli`) | 0 | 2026-12-23T11:40:31Z |

The red run is from the first build (2026-12-07); v0.32 added the green run above for the amended AC03.

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-no-behavior-change.md](changes/2026-12-24-no-behavior-change.md)
