feat(LEGACY-BASELINE): One-time baseline approval for legacy specs

## What changed

- `specone approve --baseline [IDs]` (owner only) records a one-time baseline approval for legacy specs and leaves them in `draft`; with no ID it covers every legacy spec.
- A spec that is not legacy, or a broken one, is refused with its own reason and nothing is written; a matching baseline is left as it is.
- A spec with only a baseline approval shows as `legacy` and stays out of `specone next`; guards and `specone amend` work for it (changed ACs go to `spec_review`).
- `context-1` and `approve-1` JSON schemas gain `approval.baseline`.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| LEGACY-BASELINE-AC01 | The baseline records hashes without moving the spec | plugin/cli/tests/test_legacy_baseline.py |
| LEGACY-BASELINE-AC03 | Running it again changes nothing | plugin/cli/tests/test_legacy_baseline.py |
| LEGACY-BASELINE-AC04 | Non-legacy and broken specs are refused | plugin/cli/tests/test_legacy_baseline.py |
| LEGACY-BASELINE-AC05 | A baselined spec stays legacy until it moves | plugin/cli/tests/test_legacy_baseline.py |
| LEGACY-BASELINE-AC06 | Guards and amend work for a baselined spec | plugin/cli/tests/test_legacy_baseline.py |
| LEGACY-BASELINE-AC07 | Only the owner runs it | plugin/cli/tests/test_legacy_baseline.py, plugin/cli/tests/test_owner_commands_cli.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test-spec SPEC=LEGACY-BASELINE` | 2 | 2026-12-23T05:18:27Z |
| green (last) | `make -C ../.. test-spec SPEC=LEGACY-BASELINE` | 0 | 2026-12-23T07:35:41Z |

Verify: `make -C ../.. check` passed (exit 0) at 2026-12-24T00:45:07Z.

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-legacy-baseline.md](changes/2026-12-24-legacy-baseline.md)
