# Change note: Small fixes from the second backend pilot (FRICTION-FIXES)

- Type: feature
- Date: 2026-12-11
- Spec: `specs/features/friction-fixes/spec.md`
- Commit range: 27486e8..HEAD

## What changed

- `specone trace` lists a test once when its `def` line and a comment inside it name the same AC.
- `specone next` for a spec in `verifying` says what happens: run the review if none is current, else verify (tests, lint, typecheck and the spec check).
- The implement skill (and its portable copy) tells the agent to import inside the test or add a failing stub module when the code does not exist yet, because a file-level import error is a collection error, not a valid red run; in Vite/Vitest projects it says to use a stub module.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| FRICTION-FIXES-AC01 | new | plugin/cli/tests/test_trace.py |
| FRICTION-FIXES-AC02 | new | plugin/cli/tests/test_context.py |
| FRICTION-FIXES-AC03 | new | plugin/cli/tests/test_skill_implement.py |

## Decisions made during the work

None. No review findings.

## Follow-ups

- None.
