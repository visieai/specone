# Change note: The security skill warns before an upgrade to a deprecated version (DEPRECATED-UPGRADE)

- Type: feature
- Date: 2027-01-02
- Spec: `specs/features/deprecated-upgrade/spec.md`
- Commit range: 2f684dd04..HEAD
- Review: 12 findings; by severity: blocker 0, major 3, minor 6, nit 3; by lens: security 4, spec-compliance 8; open 0, fixed 12, waived 0.

## What changed

- DEPRECATED-UPGRADE-AC01: before the first upgrade question, the security skill runs `npm view` once for each version it is about to offer (npm and pnpm). It only reads.
- DEPRECATED-UPGRADE-AC02: when npm marks the version as deprecated, the question shows npm's message and has no recommended answer. A deprecated direct upgrade leaves the upgrade plan and is asked on its own.
- DEPRECATED-UPGRADE-AC03: a check that fails blocks nothing. The upgrade is asked as before, and one line names each package that could not be checked. yarn is not checked.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| DEPRECATED-UPGRADE-AC01 | new | `plugin/cli/tests/test_deprecated_upgrade.py` |
| DEPRECATED-UPGRADE-AC02 | new | `plugin/cli/tests/test_deprecated_upgrade.py` |
| DEPRECATED-UPGRADE-AC03 | new | `plugin/cli/tests/test_deprecated_upgrade.py` |

## Decisions made during the work

- The rule is in the skill, not in `specone audit`, which talks to OSV only.
- The spec sync found three details from the review fixes that the spec did not name (plain-text message, a disallowed name or version counts as a failed check, the example in `questions.md`). They are in Constraints now; no AC changed.
- Eval 10 uses a new sample (`vulnerable-minimist`), because a bare `yes` does not answer the deprecated question.
- After done, a paid run of eval 07 failed: the skill warned and installed nothing, but its question had no letter while it asked for `A: yes`. The deprecated and the major question now start with their letter, and the eval's waiver rule no longer answers the triage plan.

## Follow-ups

- Before the release, the owner runs the eval `secure/07-dependency-upgrade` once more (paid), because its answers and checks changed.
