fix(CLEAR-QUESTIONS): Questions say what to reply, and one yes accepts every recommendation

## What changed

CLEAR-QUESTIONS-AC06 (new): an open question now ends with `Recommended: <answer>`, the answer the skill would pick from what it read, or "No recommended answer" only when it has nothing to base one on. A bare `yes`, `y`, `ok` or `recommended` takes it; any other reply is used word for word; a waiver reason keeps no recommendation. The rule is in the nine `questions.md` files and their portable copies; init step 4 names it for the knowledge questions.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| CLEAR-QUESTIONS-AC01 | Fixed-option choices use the picker in Claude Code | plugin/cli/tests/test_clear_questions.py, plugin/cli/tests/test_skill_secure.py |
| CLEAR-QUESTIONS-AC02 | Without the picker, lettered questions with stated replies | plugin/cli/tests/test_clear_questions.py, evals/agent/tests/test_runner.py, plugin/cli/tests/test_frontend_ready.py, plugin/cli/tests/test_skill_secure.py |
| CLEAR-QUESTIONS-AC03 | How a reply is read | plugin/cli/tests/test_clear_questions.py, plugin/cli/tests/test_audit_no_fix.py, plugin/cli/tests/test_security_clarity.py |
| CLEAR-QUESTIONS-AC04 | A safe default is stated, not asked | plugin/cli/tests/test_clear_questions.py, plugin/cli/tests/test_skill_init.py, plugin/cli/tests/test_skill_secure.py |
| CLEAR-QUESTIONS-AC05 | Free text and owner commands stay as they are | plugin/cli/tests/test_clear_questions.py |
| CLEAR-QUESTIONS-AC06 | An open question also has a recommended answer | plugin/cli/tests/test_clear_questions.py |

## Red and green

| Phase | Command | Exit | Time |
|---|---|---|---|
| red | make -C ../.. test-spec SPEC=CLEAR-QUESTIONS | 2 | 2026-12-24T12:08:22Z |
| green | make -C ../.. test-spec SPEC=CLEAR-QUESTIONS | 0 | 2026-12-24T12:09:50Z |
| red | make -C ../.. test-spec SPEC=CLEAR-QUESTIONS | 2 | 2026-12-24T12:12:20Z (review F7) |
| green | make -C ../.. test-spec SPEC=CLEAR-QUESTIONS | 0 | 2026-12-24T12:12:33Z |
| verify | make -C ../.. check | 0 | 2026-12-24T12:30:00Z |

## Review

Review: 7 findings; by severity: blocker 0, major 1, minor 5, nit 1; by lens: spec-compliance 7; open 0, fixed 7, waived 0.

## Waivers

Waivers: none.

## Change note

[changes/2026-12-24-clear-questions-2.md](changes/2026-12-24-clear-questions-2.md)
