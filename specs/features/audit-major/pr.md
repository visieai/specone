feat(AUDIT-MAJOR): Flag major-version security upgrades

## What changed

Amended in v0.32 only. AC02 changed with CLEAR-QUESTIONS and SECURITY-CLARITY (owner decision 2026-12-22): the security skill says "recommended" instead of "suggested", and a non-major upgrade is asked in the one upgrade plan, not in one question per package. A major upgrade is still asked separately. The skill test follows the new wording.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| AUDIT-MAJOR-AC01 | Major jumps are marked | plugin/cli/tests/test_audit.py |
| AUDIT-MAJOR-AC02 | The security skill asks major upgrades separately | plugin/cli/tests/test_skill_contract.py, plugin/cli/tests/test_skill_secure.py |
| AUDIT-MAJOR-AC03 | CI recipe in docs/security.md | plugin/cli/tests/test_audit.py |
| AUDIT-MAJOR-AC04 | The recipe skips the upload on Dependabot pull requests | plugin/cli/tests/test_audit.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-22T18:26:10Z |
| green | `make -C ../.. test` | 0 | 2026-12-22T19:22:18Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-audit-major.md](changes/2026-12-24-audit-major.md)
