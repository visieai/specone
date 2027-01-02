feat(DEPRECATED-UPGRADE): the security skill warns before an upgrade to a deprecated version

## What changed

- DEPRECATED-UPGRADE-AC01: before the first upgrade question, the security skill runs `npm view` once for each version it is about to offer (npm and pnpm). It only reads.
- DEPRECATED-UPGRADE-AC02: when npm marks the version as deprecated, the question shows npm's message and has no recommended answer. A deprecated direct upgrade leaves the upgrade plan and is asked on its own.
- DEPRECATED-UPGRADE-AC03: a check that fails blocks nothing. The upgrade is asked as before, and one line names each package that could not be checked. yarn is not checked.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| DEPRECATED-UPGRADE-AC01 | The version is checked before the first upgrade question | `plugin/cli/tests/test_deprecated_upgrade.py` |
| DEPRECATED-UPGRADE-AC02 | A deprecated version is the owner's choice | `plugin/cli/tests/test_deprecated_upgrade.py` |
| DEPRECATED-UPGRADE-AC03 | A failed check never blocks an upgrade | `plugin/cli/tests/test_deprecated_upgrade.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=DEPRECATED-UPGRADE` | 2 | 2027-01-02T02:01:27Z (0.7 s) |
| green | `make -C ../.. test-spec SPEC=DEPRECATED-UPGRADE` | 0 | 2027-01-02T02:01:54Z (0.8 s) |

The verify run is in `state.json`.

## Review

Review: 12 findings; by severity: blocker 0, major 3, minor 6, nit 3; by lens: security 4, spec-compliance 8; open 0, fixed 12, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2027-01-02-deprecated-upgrade.md](changes/2027-01-02-deprecated-upgrade.md)
