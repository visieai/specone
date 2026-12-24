# Change note: One severity mapping, stated where the two scales meet (SEVERITY-ONE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/severity-one/spec.md`
- Commit range: 3eca7329..HEAD (on v032)
- Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

One fixed mapping between specone's severities (blocker, major, minor, nit) and the security scale (critical, high, medium, low) is stated in one table in `docs/security.md`, once in the security skill, and in the line where `specone audit --sarif` writes the report. Both scales stay as they are.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SEVERITY-ONE-AC01 | new | plugin/cli/tests/test_severity_one.py |
| SEVERITY-ONE-AC02 | new | plugin/cli/tests/test_severity_one.py |
| SEVERITY-ONE-AC03 | new | plugin/cli/tests/test_severity_one.py |

## Decisions made during the work

- From proposal S5 (`docs/proposals/2026-12-22-standards-followups.md`); the owner put it into v0.32 on 2026-12-23.
- No waivers and no forced moves.

## Follow-ups

- None.
