feat(RELEASE-CHECK): One local release check runs the CI checks that can run before the release push

## What changed

- New `make release-check`: `make check`, `make mass`, `make tool-check`, both stale checks, a changelog part and `release-eval`; every part's result is reported.
- The changelog part names new specs missing from CHANGELOG.
- A dirty tree is named; the release rules name the check.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| RELEASE-CHECK-AC01 | One target runs every release check | plugin/cli/tests/test_release_check.py |
| RELEASE-CHECK-AC02 | A failed part never hides another result | plugin/cli/tests/test_release_check.py |
| RELEASE-CHECK-AC03 | A dirty tree is named | plugin/cli/tests/test_release_check.py |
| RELEASE-CHECK-AC04 | The release rules name the check | plugin/cli/tests/test_release_check.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test` (in `plugin/cli`) | 2 | 2026-12-22T16:07:28Z |
| green | `make -C ../.. test-spec SPEC=RELEASE-CHECK` (in `plugin/cli`) | 0 | 2026-12-23T11:40:38Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-release-check.md](changes/2026-12-24-release-check.md)
