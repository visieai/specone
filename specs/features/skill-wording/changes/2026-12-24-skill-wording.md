# Change note: Skill wording: portable references, stdin rule, verify and done text, requirement check (SKILL-WORDING)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/skill-wording/spec.md`
- Commit range: 3eca73295cf46909e9ec878e321dbef74493eb08..HEAD
- Review: no findings.

## What changed

- Only amended in v0.32 (AC text); the earlier change is in `changes/2026-12-12-skill-wording.md`.
- AC04 (WAIVE-ONE): done still stops early on open majors; `findings accept` is gone, so the AC names only the waive path.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| SKILL-WORDING-AC01 Portable references exist | unchanged | `plugin/cli/tests/test_skill_wording.py` |
| SKILL-WORDING-AC02 One stdin rule | unchanged | `plugin/cli/tests/test_skill_review.py`, `plugin/cli/tests/test_skill_review16.py`, `plugin/cli/tests/test_skill_verify.py`, `plugin/cli/tests/test_skill_wording.py` |
| SKILL-WORDING-AC03 Verify names both test commands | unchanged | `plugin/cli/tests/test_skill_verify.py`, `plugin/cli/tests/test_skill_wording.py` |
| SKILL-WORDING-AC04 Done stops early on open majors | changed | `plugin/cli/tests/test_skill_wording.py` |
| SKILL-WORDING-AC05 Requirements covered | unchanged | `plugin/cli/tests/test_skill_wording.py` |

## Decisions made during the work

- AC04 amended with WAIVE-ONE (2026-12-23); owner re-approval.
- No waived findings and no forced moves.

## Follow-ups

- None.
