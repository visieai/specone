feat(CI-SPEED): Faster CI: quick pull request checks, full OS tests in the merge queue

## What changed

CI-SPEED-AC01 now lists a third trigger: the `ci` workflow can be started by hand (`workflow_dispatch`, GUARD-WINDOWS-AC03), and that run, like the merge queue, runs every macOS, Windows and fixture step. Pull request runs are unchanged and still skip those steps.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CI-SPEED-AC01 | A pull request runs only the fast checks | plugin/cli/tests/test_ci_cache.py, plugin/cli/tests/test_ci_dedup.py, plugin/cli/tests/test_ci_docs_fast.py, plugin/cli/tests/test_ci_fast.py, plugin/cli/tests/test_ci_hygiene.py, plugin/cli/tests/test_ci_queue_macos.py, plugin/cli/tests/test_ci_speed.py, plugin/cli/tests/test_fetch_release_tag.py |
| CI-SPEED-AC02 | The required checks report on both events | plugin/cli/tests/test_ci_speed.py, plugin/cli/tests/test_dist.py, plugin/cli/tests/test_windows.py |
| CI-SPEED-AC03 | The Windows tests split over 2 runners | plugin/cli/tests/test_ci_speed.py, plugin/cli/tests/test_ci_windows_fast.py |
| CI-SPEED-AC04 | Older pull request runs are cancelled | plugin/cli/tests/test_ci_speed.py |
| CI-SPEED-AC05 | The docs say where each check runs | plugin/cli/tests/test_ci_docs_fast.py, plugin/cli/tests/test_ci_speed.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=CI-SPEED` (in `plugin/cli`) | 0 | 2026-12-24T12:19:17Z |
| green | `make -C ../.. test-spec SPEC=CI-SPEED` (in `plugin/cli`) | 0 | 2026-12-24T12:22:01Z |

The red run passed: GUARD-WINDOWS had already added the trigger, so the amended test held at once (behavior already exists; the move used `--no-behavior-change`).

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-ci-speed-2.md](changes/2026-12-24-ci-speed-2.md)
