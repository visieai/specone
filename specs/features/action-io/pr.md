fix(ACTION-IO): reject Windows drive and backslash paths in specs-path

This finishes work another tool started on spec ACTION-IO (AC03).

## What changed

The review Action rejects a `specs-path` that leaves the checkout on Windows runners: backslash values such as `..\outside` and drive-qualified values such as `C:/outside` or `C:outside` now fail early with an input error naming `specs-path`, before any review call. Also adds the review app's unit-test command to `.specone/config.toml` for `specone testrun`.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| ACTION-IO-AC03 | Invalid inputs stop early | `review/tests/test_action_io.py` (`test_ACTION_IO_AC03_specs_path_rejects_windows_parent_separator`, `..._windows_drive`) |

## Red and green

- red: `PYTHONPATH=src python3 -m unittest` (review/), exit 1, with the drive check reverted, 2026-12-12
- green: `PYTHONPATH=src python3 -m unittest` (review/), exit 0, 983 tests, 2026-12-12
- verify: `make -C .. check`, exit 0

## Review

Spec-compliance and security reviewers (independent agents): 0 blockers, 0 majors, 2 minor, 1 nit, all left open. Every bypass tried (`C:outside`, `c:\x`, UNC, `//server/share`, `\\?\C:\x`, `a/../../x`, `%2e%2e/`, `/x`) is refused or harmless.

## Waivers

Waivers: none

## Change note

[changes/2026-12-12-action-io.md](changes/2026-12-12-action-io.md)
