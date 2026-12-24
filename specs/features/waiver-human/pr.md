feat(WAIVER-HUMAN): Only the owner stores an advisory waiver

## What changed

- `specone audit waive <advisory ID> --reason <reason>` (owner) stores one advisory waiver in `.specone/audit-waivers.toml` for 30 days.
- `specone audit --sarif --input` keeps a run's waivers in the report only.
- `/specone:waive` also takes an advisory ID and reason; the guard refuses an agent's `specone audit waive`.
- The security skill shows the owner the command that stores a waiver.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| WAIVER-HUMAN-AC01 | specone audit waive stores one advisory waiver | plugin/cli/tests/test_json_contract.py, plugin/cli/tests/test_waiver_human.py |
| WAIVER-HUMAN-AC02 | The report run no longer stores waivers | plugin/cli/tests/test_waiver_human.py |
| WAIVER-HUMAN-AC03 | /specone:waive also takes an advisory | plugin/cli/tests/test_waiver_human.py |
| WAIVER-HUMAN-AC04 | The guard refuses an agent's audit waive | plugin/cli/tests/test_waiver_human.py |
| WAIVER-HUMAN-AC05 | The security skill shows the owner's command | plugin/cli/tests/test_waiver_human.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test-spec SPEC=WAIVER-HUMAN` | 2 | 2026-12-23T10:05:12Z |
| green (last) | `make -C ../.. test-spec SPEC=WAIVER-HUMAN` | 0 | 2026-12-23T16:56:45Z |

Verify: `make -C ../.. check` passed (exit 0) at 2026-12-24T00:45:07Z.

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-waiver-human.md](changes/2026-12-24-waiver-human.md)
