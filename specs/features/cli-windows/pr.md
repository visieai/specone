feat(CLI-WINDOWS): specone runs and is tested on Windows and macOS

## What changed

Amended only in v0.32, no new behavior in this spec. AC03 follows CI-SPEED-AC01/AC02: the macOS and Windows tests run in the merge queue, and a pull request reports their checks with the steps skipped. The behavior was built and tested by CI-SPEED.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CLI-WINDOWS-AC01 | Commands that use git work on Windows | `plugin/cli/tests/test_windows.py` |
| CLI-WINDOWS-AC02 | Same bytes on every checkout | `plugin/cli/tests/__init__.py`, `plugin/cli/tests/test_windows.py`, `review/tests/__init__.py` |
| CLI-WINDOWS-AC03 | macOS and Windows in CI | `plugin/cli/tests/support.py`, `plugin/cli/tests/test_windows.py`, `review/tests/support/real_specone.py` |
| CLI-WINDOWS-AC04 | git missing, slow or loud | `plugin/cli/tests/test_windows.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `PYTHONPATH=src python3 -m unittest tests.test_windows` | 1 | 2026-12-06T20:05:44Z |
| green | `make -C ../.. test-spec SPEC=CLI-WINDOWS` | 0 | 2026-12-23T11:23:33Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-cli-windows.md](changes/2026-12-24-cli-windows.md)
