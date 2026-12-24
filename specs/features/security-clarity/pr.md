feat(SECURITY-CLARITY): a security result anyone can read and act on

## What changed

- `/specone:security` shows one summary line with counts by severity first, and says so when the dependency check could not run (AC01).
- What the user sees uses the words critical, high, medium and low; after SEVERITY-ONE the skill states the one mapping line in step 5 and shows it after the report path in step 9 (AC02).
- Each item has a why-it-matters line and a fix line (AC03).
- Non-major upgrades form one plan that one `yes` accepts; each major upgrade is asked alone with its release-notes warning and no recommended answer (AC04). Node installs now add `--ignore-scripts` (AUDIT-SAFE-INSTALL-AC04).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SECURITY-CLARITY-AC01 | A summary line comes first | plugin/cli/tests/test_security_clarity.py |
| SECURITY-CLARITY-AC02 | Standard severity words in what the user sees | plugin/cli/tests/test_clear_questions.py, plugin/cli/tests/test_security_clarity.py |
| SECURITY-CLARITY-AC03 | Each item says why it matters and what the fix does | plugin/cli/tests/test_security_clarity.py |
| SECURITY-CLARITY-AC04 | One upgrade plan for non-major upgrades; each major alone | plugin/cli/tests/test_security_clarity.py, plugin/cli/tests/test_skill_secure.py |

## Red and green

| Phase | Command | Exit | Time |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-22T16:15:53Z |
| green | `make -C ../.. test` | 0 | 2026-12-23T09:58:34Z |

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-security-clarity.md](changes/2026-12-24-security-clarity.md)
