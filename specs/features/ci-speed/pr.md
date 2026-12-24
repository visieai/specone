feat(CI-SPEED): Faster CI: quick pull request checks, full OS tests in the merge queue

## What changed

A pull request CI run now does only lint, types and the Linux tests (`check (3.11)` and `check (3.15)`); `os-tests` and `mass` report success in seconds with their steps skipped. macOS, Windows and the fixture, tool-check and benchmark steps run once, in the merge queue. The Windows tests split over 2 runners (`par_tests.py --shard K/N`), a new push cancels the older pull request run, and the docs say where each check runs. Expected outcome: median pull request CI time 6 minutes or less (from 10.4).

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
| red | `make -C ../.. test-spec SPEC=CI-SPEED` (in `plugin/cli`) | 2 | 2026-12-23T09:42:35Z |
| green | `make -C ../.. test-spec SPEC=CI-SPEED` (in `plugin/cli`) | 0 | 2026-12-23T09:48:18Z |
| verify | `make -C ../.. check` (in `plugin/cli`) | 0 | 2026-12-24T00:45:07Z |
| verify | `make -C ../.. test-spec SPEC=CI-SPEED` (in `plugin/cli`) | 0 | 2026-12-24T00:55:03Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-ci-speed.md](changes/2026-12-24-ci-speed.md)
