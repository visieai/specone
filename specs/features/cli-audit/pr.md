feat(CLI-AUDIT): specone audit: dependency vulnerabilities and the security report

## What changed

Amended in v0.32 only. AC02 changed twice: WAIVER-STORE stored advisory waivers in `.specone/audit-waivers.toml` for 30 days, then WAIVER-HUMAN made the report run stop storing them; the owner stores an advisory waiver with `specone audit waive`. The behavior was built and proven by WAIVER-STORE and WAIVER-HUMAN; this spec's tests stay green.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CLI-AUDIT-AC01 | Dependency vulnerabilities | plugin/cli/tests/test_audit.py |
| CLI-AUDIT-AC02 | SARIF report with the code findings | plugin/cli/tests/test_audit.py, plugin/cli/tests/test_skill_secure.py |
| CLI-AUDIT-AC03 | One upgrade per package | plugin/cli/tests/test_audit.py, plugin/cli/tests/test_skill_secure.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | none recorded (AC text amend; behavior proven by the amending specs' red runs) | | |
| green | `make -C ../.. test-spec SPEC=CLI-AUDIT` | 0 | 2026-12-23T12:10:31Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-cli-audit.md](changes/2026-12-24-cli-audit.md)
