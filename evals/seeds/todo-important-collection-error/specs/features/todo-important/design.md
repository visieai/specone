# Design: Users can mark a todo as important (TODO-IMPORTANT)

<!-- Made up for the evals (QA-MASS constraints); not a real design. -->

## Host plan

None.

## Approach

One small module in `src/todos/` marks a todo and sorts the list; no new
dependency.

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

- [x] 1.1 Write failing tests for marking and sorting (covers: TODO-IMPORTANT-AC01, TODO-IMPORTANT-AC02)
- [ ] 1.2 Build `src/todos/important.js` (covers: TODO-IMPORTANT-AC01, TODO-IMPORTANT-AC02; new pattern: the first todo flag)
