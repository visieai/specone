feat(CI-FAST): Faster CI with no duplicate runs

## What changed

CI-FAST-AC03 now lists a third trigger: besides `pull_request` to `main` and `merge_group`, the `ci` workflow can be started by hand (`workflow_dispatch`, GUARD-WINDOWS-AC03). There is still no `push` trigger.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CI-FAST-AC01 | The OS jobs run the tests in parallel | plugin/cli/tests/test_ci_fast.py, plugin/cli/tests/test_windows.py |
| CI-FAST-AC02 | pip downloads are cached | plugin/cli/tests/test_ci_fast.py |
| CI-FAST-AC03 | No CI run on a push to main | plugin/cli/tests/test_ci_fast.py, plugin/cli/tests/test_dist.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=CI-FAST` (in `plugin/cli`) | 0 | 2026-12-24T12:20:34Z |
| green | `make -C ../.. test-spec SPEC=CI-FAST` (in `plugin/cli`) | 0 | 2026-12-24T12:22:55Z |

The red run passed: GUARD-WINDOWS had already added the trigger, so the amended test held at once (behavior already exists; the move used `--no-behavior-change`).

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-ci-fast.md](changes/2026-12-24-ci-fast.md)
