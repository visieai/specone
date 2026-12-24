# Change note: A security result anyone can read and act on (SECURITY-CLARITY)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/security-clarity/spec.md`
- Commit range: 3eca7329..HEAD
- Review: 1 finding; by severity: blocker 0, major 0, minor 0, nit 1; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

- `/specone:security` shows one summary line with counts by severity first, and says so when the dependency check could not run (AC01).
- What the user sees uses the words critical, high, medium and low; after SEVERITY-ONE the skill states the one mapping line in step 5 and shows it after the report path in step 9 (AC02).
- Each item has a why-it-matters line and a fix line (AC03).
- Non-major upgrades form one plan that one `yes` accepts; each major upgrade is asked alone with its release-notes warning and no recommended answer (AC04). Node installs now add `--ignore-scripts` (AUDIT-SAFE-INSTALL-AC04).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SECURITY-CLARITY-AC01 | new | plugin/cli/tests/test_security_clarity.py |
| SECURITY-CLARITY-AC02 | new | plugin/cli/tests/test_clear_questions.py, plugin/cli/tests/test_security_clarity.py |
| SECURITY-CLARITY-AC03 | new | plugin/cli/tests/test_security_clarity.py |
| SECURITY-CLARITY-AC04 | new | plugin/cli/tests/test_security_clarity.py, plugin/cli/tests/test_skill_secure.py |

## Decisions made during the work

- Review nit F1 was fixed.
- Waived review findings: none. Forced moves: none.

## Follow-ups

- None.
