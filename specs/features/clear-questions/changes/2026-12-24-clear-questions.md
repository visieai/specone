# Change note: Questions say what to reply, and one yes accepts every recommendation (CLEAR-QUESTIONS)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/clear-questions/spec.md`
- Commit range: 3eca732..HEAD (on v032)
- Review: 6 findings; by severity: blocker 0, major 1, minor 4, nit 1; by lens: spec-compliance 6; open 0, fixed 6, waived 0.

## What changed

- Skills ask fixed-option questions with the AskUserQuestion picker when it is present, recommended option first and labeled "(Recommended)".
- Without the picker, questions are lettered, list the replies they accept and their recommendation, and one `yes` (or `recommended`) accepts every recommendation.
- A reply that mixes `yes` and lettered answers takes the letters and the recommendation for the rest; an unclear reply is asked once more, never guessed.
- A safe default that needs no new dependency is stated, not asked.
- Final audit fix: the eval runner sends its fallback reply as it is to lettered questions.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| CLEAR-QUESTIONS-AC01 | new | plugin/cli/tests/test_clear_questions.py, plugin/cli/tests/test_skill_secure.py |
| CLEAR-QUESTIONS-AC02 | new | plugin/cli/tests/test_clear_questions.py, plugin/cli/tests/test_frontend_ready.py, plugin/cli/tests/test_skill_secure.py |
| CLEAR-QUESTIONS-AC03 | new | plugin/cli/tests/test_audit_no_fix.py, plugin/cli/tests/test_clear_questions.py, plugin/cli/tests/test_security_clarity.py |
| CLEAR-QUESTIONS-AC04 | new | plugin/cli/tests/test_clear_questions.py, plugin/cli/tests/test_skill_init.py, plugin/cli/tests/test_skill_secure.py |
| CLEAR-QUESTIONS-AC05 | new | plugin/cli/tests/test_clear_questions.py |

## Decisions made during the work

- Owner decision 2026-12-22: `recommended` is also an accept word (AC03).
- SECURITY-CLARITY-AC02 amended AC01 (second set "Only critical, high and unknown"; end review F6).
- WAIVE-ONE amended AC05 (accept removed; waive takes a reason type).
- No waivers and no forced moves.

## Follow-ups

- None.
