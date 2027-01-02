# Change note: The security skill loads fix details only for a fix (SECURITY-SKILL-SPLIT)

- Type: feature
- Date: 2027-01-01
- Spec: `specs/features/security-skill-split/spec.md`
- Commit range: d31ff3c74..HEAD
- Review: 4 findings; by severity: blocker 0, major 1, minor 2, nit 1; by lens: task 4; open 0, fixed 4, waived 0.

## What changed

- SECURITY-SKILL-SPLIT-AC01: the security skill reads its fix instructions from a new file, `fix.md`, only when something was picked. `SKILL.md` went from 567 to 463 lines. When `fix.md` cannot be read, the skill fixes nothing and keeps the picked items open.
- SECURITY-SKILL-SPLIT-AC02: every fix rule moved with the same meaning. The safety rules also stay in `SKILL.md`, and each pointer to a moved rule names `fix.md`.
- SECURITY-SKILL-SPLIT-AC03: the copies for other tools have `fix.md` too. `specone init` adds it and updates an unedited old copy; an edited copy is kept.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SECURITY-SKILL-SPLIT-AC01 | new | `plugin/cli/tests/test_security_skill_split.py` |
| SECURITY-SKILL-SPLIT-AC02 | new | `plugin/cli/tests/test_security_skill_split.py`, `plugin/cli/tests/test_skill_secure.py` |
| SECURITY-SKILL-SPLIT-AC03 | new | `plugin/cli/tests/test_security_skill_split.py` |

## Decisions made during the work

- The upgrade plan question now shows its reply, `` Next: `yes` ``. The rule already applied through `questions.md`; OWNER-INPUT-AC02 needs it written in a block of its own.
- The clean-tree rule in `SKILL.md` has no exception: `fix.md` says when to check.
- The review found an old order check that passed for the wrong reason once the linked files were joined. It is tied to the step heading again, and two other checks were made stricter.
- The verify run covers this spec together with CLAIM-DONE and TIMEOUT-SWEEP, which were merged into this branch first.

## Follow-ups

- Before the release, the owner runs `make security-bench` and the evals `secure/06-fix-and-waive` and `secure/07-dependency-upgrade` once each (paid). Both evals passed on 2027-01-02, after their out-of-date setup was repaired.
