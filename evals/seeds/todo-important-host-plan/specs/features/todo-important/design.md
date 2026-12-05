# Design: Users can mark a todo as important (TODO-IMPORTANT)

<!-- Made up for the evals (QA-MASS constraints); not a real design. -->

## Host plan

`specs/001-todo-important/tasks.md` (Spec Kit), with `plan.md` next to it.

## Approach

Follow the host plan.

## Files to change

| File | Change | ACs |
|---|---|---|
| `src/todos/important.js` | New: mark a todo and sort important todos first | TODO-IMPORTANT-AC01, TODO-IMPORTANT-AC02 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `node:test`, `node:assert` | Node 22+ | Node docs |

## New dependencies

None.

## Tasks

- [ ] 1.1 Host tasks T001, T003 (covers: TODO-IMPORTANT-AC01)
- [ ] 1.2 Host tasks T002, T004 (covers: TODO-IMPORTANT-AC02)
