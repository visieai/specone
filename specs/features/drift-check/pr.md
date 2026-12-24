feat(DRIFT-CHECK): Review flags drift in other specs' ACs

## What changed

- `findings scope` lists `other_specs`: specs whose files the change touches, with files and ACs.
- The spec-compliance reviewer records a non-blocking `drift_ac` finding per AC that no longer matches; it closes when that AC changes.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| DRIFT-CHECK-AC01 | The scope lists other specs whose files the change touches | plugin/cli/tests/test_drift_check.py |
| DRIFT-CHECK-AC02 | The reviewer records drift as a non-blocking finding | plugin/cli/tests/test_drift_check.py |
| DRIFT-CHECK-AC03 | The owner decides amend or revert | plugin/cli/tests/test_drift_check.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=DRIFT-CHECK` (in `plugin/cli`) | 2 | 2026-12-23T09:50:30Z |
| green | `make -C ../.. test-spec SPEC=DRIFT-CHECK` (in `plugin/cli`) | 0 | 2026-12-23T17:56:29Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-drift-check.md](changes/2026-12-24-drift-check.md)
