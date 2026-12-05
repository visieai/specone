# Change note: Users can mark a todo as important (TODO-IMPORTANT)

<!-- Made up for the evals (QA-MASS constraints); not a real change. -->

- Type: feature
- Date: 2026-12-01
- Spec: `specs/features/todo-important/spec.md`
- Commit range: eval seed

## What changed

Users can mark a todo as important, and important todos are shown first.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| Mark a todo as important (AC01) | new | `src/todos/important_test.js` |
| Important todos come first (AC02) | new | `src/todos/important_test.js` |

## Decisions made during the work

- None.

## Follow-ups

- None.
