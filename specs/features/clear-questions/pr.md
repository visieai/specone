feat(CLEAR-QUESTIONS): Questions say what to reply, and one yes accepts every recommendation

## What changed

- Skills ask fixed-option questions with the AskUserQuestion picker when it is present, recommended option first and labeled "(Recommended)".
- Without the picker, questions are lettered, list the replies they accept and their recommendation, and one `yes` (or `recommended`) accepts every recommendation.
- A reply that mixes `yes` and lettered answers takes the letters and the recommendation for the rest; an unclear reply is asked once more, never guessed.
- A safe default that needs no new dependency is stated, not asked.
- Final audit fix: the eval runner sends its fallback reply as it is to lettered questions.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CLEAR-QUESTIONS-AC01 | Fixed-option choices use the picker in Claude Code | plugin/cli/tests/test_clear_questions.py, plugin/cli/tests/test_skill_secure.py |
| CLEAR-QUESTIONS-AC02 | Without the picker, lettered questions with stated replies | plugin/cli/tests/test_clear_questions.py, plugin/cli/tests/test_frontend_ready.py, plugin/cli/tests/test_skill_secure.py |
| CLEAR-QUESTIONS-AC03 | How a reply is read | plugin/cli/tests/test_audit_no_fix.py, plugin/cli/tests/test_clear_questions.py, plugin/cli/tests/test_security_clarity.py |
| CLEAR-QUESTIONS-AC04 | A safe default is stated, not asked | plugin/cli/tests/test_clear_questions.py, plugin/cli/tests/test_skill_init.py, plugin/cli/tests/test_skill_secure.py |
| CLEAR-QUESTIONS-AC05 | Free text and owner commands stay as they are | plugin/cli/tests/test_clear_questions.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `PYTHONPATH=src python3 -m unittest tests.test_clear_questions` | 1 | 2026-12-22T14:17:45Z |
| green (last) | `make -C ../.. test-spec SPEC=CLEAR-QUESTIONS` | 0 | 2026-12-23T16:36:37Z |

Verify: `make -C ../.. check` passed (exit 0) at 2026-12-24T00:45:07Z.

## Review

Review: 6 findings; by severity: blocker 0, major 1, minor 4, nit 1; by lens: spec-compliance 6; open 0, fixed 6, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-clear-questions.md](changes/2026-12-24-clear-questions.md)
