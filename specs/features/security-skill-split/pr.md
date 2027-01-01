feat(SECURITY-SKILL-SPLIT): the security skill loads fix details only for a fix

## What changed

- SECURITY-SKILL-SPLIT-AC01: the security skill reads its fix instructions from a new file, `fix.md`, only when something was picked. `SKILL.md` went from 567 to 463 lines. When `fix.md` cannot be read, the skill fixes nothing and keeps the picked items open.
- SECURITY-SKILL-SPLIT-AC02: every fix rule moved with the same meaning. The safety rules also stay in `SKILL.md`, and each pointer to a moved rule names `fix.md`.
- SECURITY-SKILL-SPLIT-AC03: the copies for other tools have `fix.md` too. `specone init` adds it and updates an unedited old copy; an edited copy is kept.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SECURITY-SKILL-SPLIT-AC01 | The fix instructions load only for a fix | `plugin/cli/tests/test_security_skill_split.py` |
| SECURITY-SKILL-SPLIT-AC02 | No rule is lost | `plugin/cli/tests/test_security_skill_split.py`, `plugin/cli/tests/test_skill_secure.py` |
| SECURITY-SKILL-SPLIT-AC03 | Every tool gets the new file | `plugin/cli/tests/test_security_skill_split.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=SECURITY-SKILL-SPLIT` | 2 | 2027-01-01T12:56:04Z (3.0 s) |
| green | `make -C ../.. test-spec SPEC=SECURITY-SKILL-SPLIT` | 0 | 2027-01-01T13:23:27Z (2.6 s) |

The verify run is in `state.json`.

## Review

Review: 4 findings; by severity: blocker 0, major 1, minor 2, nit 1; by lens: task 4; open 0, fixed 4, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2027-01-01-security-skill-split.md](changes/2027-01-01-security-skill-split.md)
