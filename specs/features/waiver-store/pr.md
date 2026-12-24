feat(WAIVER-STORE): Stored waivers for audit advisories, with an expiry date

## What changed

Advisory waivers are stored in one committed file with a reason and an expiry date (30 days). Only the owner stores one (`specone audit waive` or `/specone:waive`, by WAIVER-HUMAN); every audit output shows it, the security skill does not ask again, an expired or broken waiver never hides an advisory, and agents cannot write the file.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| WAIVER-STORE-AC01 | The owner's command stores advisory waivers | `plugin/cli/tests/test_audit.py`, `plugin/cli/tests/test_waiver_store.py` |
| WAIVER-STORE-AC02 | Every audit output shows a stored waiver | `plugin/cli/tests/test_waiver_human.py`, `plugin/cli/tests/test_waiver_store.py` |
| WAIVER-STORE-AC03 | The security skill does not ask again | `plugin/cli/tests/test_waiver_store.py` |
| WAIVER-STORE-AC04 | An expired or broken waiver never hides an advisory | `plugin/cli/tests/test_waiver_store.py` |
| WAIVER-STORE-AC05 | Agents cannot write the waiver file | `plugin/cli/tests/test_guard_audit.py`, `plugin/cli/tests/test_waiver_store.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=WAIVER-STORE` | 2 | 2026-12-23T06:34:05Z |
| green | `make -C ../.. test-spec SPEC=WAIVER-STORE` | 0 | 2026-12-23T11:40:20Z |

## Review

Review: 3 findings; by severity: blocker 0, major 0, minor 2, nit 1; by lens: security 1, spec-compliance 2; open 0, fixed 3, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-waiver-store.md](changes/2026-12-24-waiver-store.md)
