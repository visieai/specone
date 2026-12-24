feat(SKILL-WORDING): Skill wording: portable references, stdin rule, verify and done text, requirement check

## What changed

- Only amended in v0.32 (AC text); the earlier change is in `changes/2026-12-12-skill-wording.md`.
- AC04 (WAIVE-ONE): done still stops early on open majors; `findings accept` is gone, so the AC names only the waive path.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SKILL-WORDING-AC01 | Portable references exist | plugin/cli/tests/test_skill_wording.py |
| SKILL-WORDING-AC02 | One stdin rule | plugin/cli/tests/test_skill_review.py, plugin/cli/tests/test_skill_review16.py, plugin/cli/tests/test_skill_verify.py, plugin/cli/tests/test_skill_wording.py |
| SKILL-WORDING-AC03 | Verify names both test commands | plugin/cli/tests/test_skill_verify.py, plugin/cli/tests/test_skill_wording.py |
| SKILL-WORDING-AC04 | Done stops early on open majors | plugin/cli/tests/test_skill_wording.py |
| SKILL-WORDING-AC05 | Requirements covered | plugin/cli/tests/test_skill_wording.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test` | 2 | 2026-12-12T13:13:26Z |
| green (last) | `make -C ../.. test-spec SPEC=SKILL-WORDING` | 0 | 2026-12-23T16:56:30Z |

Verify: `make -C ../.. check` passed (exit 0).

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-skill-wording.md](changes/2026-12-24-skill-wording.md)
