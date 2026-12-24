feat(README-SECURITY): The README shows what the security check does

## What changed

The README has a short "Security check" section after Commands (at most 30 lines): what `/specone:security` checks, how to start it in each tool, an example result in the shown format, and where the details are.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| README-SECURITY-AC01 | A short section after Commands | plugin/cli/tests/test_readme_security.py |
| README-SECURITY-AC02 | It says what the check does, accurately | plugin/cli/tests/test_readme_security.py |
| README-SECURITY-AC03 | How to start it in each tool | plugin/cli/tests/test_readme_security.py |
| README-SECURITY-AC04 | An example result in the shown format | plugin/cli/tests/test_readme_security.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test` | 2 | 2026-12-22T19:31:45Z |
| green (last) | `make -C ../.. test-spec SPEC=README-SECURITY` | 0 | 2026-12-23T13:09:33Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-readme-security.md](changes/2026-12-24-readme-security.md)
