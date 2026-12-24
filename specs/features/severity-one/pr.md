feat(SEVERITY-ONE): One severity mapping, stated where the two scales meet

## What changed

One fixed mapping between specone's severities (blocker, major, minor, nit) and the security scale (critical, high, medium, low) is stated in one table in `docs/security.md`, once in the security skill, and in the line where `specone audit --sarif` writes the report. Both scales stay as they are.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SEVERITY-ONE-AC01 | One mapping table in docs/security.md | plugin/cli/tests/test_severity_one.py |
| SEVERITY-ONE-AC02 | The audit report line states the mapping | plugin/cli/tests/test_severity_one.py |
| SEVERITY-ONE-AC03 | The security skill states it once and shows it with the report | plugin/cli/tests/test_severity_one.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test-spec SPEC=SEVERITY-ONE` | 2 | 2026-12-23T05:01:51Z |
| green (last) | `make -C ../.. test` | 0 | 2026-12-23T08:12:12Z |

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-severity-one.md](changes/2026-12-24-severity-one.md)
