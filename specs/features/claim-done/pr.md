feat(CLAIM-DONE): a finished spec shows no stalled build

## What changed

- CLAIM-DONE-AC01: `specone status` and `specone next` show no build and no `build_elsewhere` warning for a spec that is done or cancelled. Running its tests again, or taking it over, no longer opens its build record. Records left open by an older specone version are hidden too, also when their folder is gone.
- CLAIM-DONE-AC02: a spec that is reopened and built again shows its build again, also in a folder where it is still done. A build record whose spec state cannot be read is still shown.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CLAIM-DONE-AC01 | A finished spec never shows a build | `plugin/cli/tests/test_claims.py` |
| CLAIM-DONE-AC02 | A spec that is built again shows its build again | `plugin/cli/tests/test_claims.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=CLAIM-DONE` | 2 | 2027-01-01T12:33:09Z (8.0 s) |
| green | `make -C ../.. test-spec SPEC=CLAIM-DONE` | 0 | 2027-01-01T12:39:29Z (6.6 s) |

The verify run is in `state.json`.

## Review

Review: 2 findings; by severity: blocker 0, major 0, minor 1, nit 1; by lens: spec-compliance 2; open 0, fixed 2, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2027-01-01-claim-done.md](changes/2027-01-01-claim-done.md)
