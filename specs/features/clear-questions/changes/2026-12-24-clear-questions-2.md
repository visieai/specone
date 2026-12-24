# Change note: Questions say what to reply, and one yes accepts every recommendation (CLEAR-QUESTIONS)

- Type: fix
- Date: 2026-12-24
- Spec: `specs/features/clear-questions/spec.md`
- Commit range: 3eca7329..HEAD (on fx3)
- Review: 7 findings; by severity: blocker 0, major 1, minor 5, nit 1; by lens: spec-compliance 7; open 0, fixed 7, waived 0.

## What changed

CLEAR-QUESTIONS-AC06 (new): an open question (a typed answer, such as what the feature should do, a version or a test command) now ends with `Recommended: <answer>`, the answer the skill would pick from what it read, or "No recommended answer" only when it has nothing to base one on. A bare `yes`, `y`, `ok` or `recommended` takes it; any other reply is the user's own answer, used word for word; a waiver reason still has no recommendation. The rule is in the nine identical `questions.md` files and their portable copies; init step 4 also says its knowledge questions end with `Recommended:` (review F7).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| CLEAR-QUESTIONS-AC01 | unchanged | plugin/cli/tests/test_clear_questions.py, plugin/cli/tests/test_skill_secure.py |
| CLEAR-QUESTIONS-AC02 | unchanged | plugin/cli/tests/test_clear_questions.py, evals/agent/tests/test_runner.py, plugin/cli/tests/test_frontend_ready.py, plugin/cli/tests/test_skill_secure.py |
| CLEAR-QUESTIONS-AC03 | unchanged | plugin/cli/tests/test_clear_questions.py, plugin/cli/tests/test_audit_no_fix.py, plugin/cli/tests/test_security_clarity.py |
| CLEAR-QUESTIONS-AC04 | unchanged | plugin/cli/tests/test_clear_questions.py, plugin/cli/tests/test_skill_init.py, plugin/cli/tests/test_skill_secure.py |
| CLEAR-QUESTIONS-AC05 | unchanged | plugin/cli/tests/test_clear_questions.py |
| CLEAR-QUESTIONS-AC06 | new | plugin/cli/tests/test_clear_questions.py |

## Decisions made during the work

- Owner rule 2026-12-24 (release eval init/01-confirm-stack): an open question always has a recommended answer (new AC06, approved).
- Review F7 (minor, fixed): init step 4 names the `Recommended:` ending for the knowledge-curator questions.
- No waivers and no forced moves.

## Follow-ups

- None.

Earlier note: [2026-12-24-clear-questions.md](2026-12-24-clear-questions.md).
