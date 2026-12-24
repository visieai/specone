feat(UPGRADE-TEST): CI proves an upgrade from the previous release keeps skills, specs and state

## What changed

CI now builds a project with the previous release's own CLI and upgrades it with the CLI at `HEAD`: every untouched skill copy is updated (or removed when the release no longer ships it), never a conflict; old specs and `state.json` still read; an edited copy stays a conflict and stays untouched. The previous release tag is fetched alone (`scripts/fetch_release_tag.py`) and the test fails closed without it. It runs on Linux in every CI run and on macOS and Windows in the merge queue.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| UPGRADE-TEST-AC01 | The previous release's project upgrades with update, never conflict | plugin/cli/tests/test_upgrade_release.py |
| UPGRADE-TEST-AC02 | Old specs and state.json still read | plugin/cli/tests/test_upgrade_release.py |
| UPGRADE-TEST-AC03 | An edited copy stays a conflict and stays untouched | plugin/cli/tests/test_upgrade_release.py |
| UPGRADE-TEST-AC04 | It runs on every OS and fails closed without the tag | plugin/cli/tests/test_fetch_release_tag.py, plugin/cli/tests/test_upgrade_release.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `cd plugin/cli && PYTHONPATH=src ../../.venv/bin/python -m unittest tests.test_upgrade_release` (in `plugin/cli`) | 1 | 2026-12-22T16:35:36Z |
| red | `PYTHONPATH=src ../../.venv/bin/python -m unittest tests.test_upgrade_release` (in `plugin/cli`) | 1 | 2026-12-22T16:35:40Z |
| green | `PYTHONPATH=src ../../.venv/bin/python -m unittest tests.test_upgrade_release` (in `plugin/cli`) | 0 | 2026-12-22T16:36:26Z |
| green | `PYTHONPATH=src ../../.venv/bin/python -m unittest tests.test_upgrade_release` (in `plugin/cli`) | 0 | 2026-12-22T16:38:26Z |
| green | `make -C ../.. test` (in `plugin/cli`) | 0 | 2026-12-22T16:39:06Z |
| red | `make -C ../.. test` (in `plugin/cli`) | 2 | 2026-12-22T23:55:34Z |
| green | `make -C ../.. test` (in `plugin/cli`) | 0 | 2026-12-23T00:16:03Z |
| green | `make -C ../.. test` (in `plugin/cli`) | 0 | 2026-12-23T08:44:46Z |
| green | `make -C ../.. test-spec SPEC=UPGRADE-TEST` (in `plugin/cli`) | 0 | 2026-12-23T11:40:15Z |
| green | `make -C ../.. test-spec SPEC=UPGRADE-TEST` (in `plugin/cli`) | 0 | 2026-12-23T18:08:50Z |
| verify | `make -C ../.. check` (in `plugin/cli`) | 0 | 2026-12-24T00:45:07Z |

The red run at 16:35:36Z failed to start (`cd plugin/cli` from `plugin/cli`); the valid red run is the next one.

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-upgrade-test.md](changes/2026-12-24-upgrade-test.md)
