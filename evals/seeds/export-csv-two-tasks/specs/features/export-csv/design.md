# Design: Export todos as CSV (EXPORT-CSV)

<!-- Made up for the evals (QA-MASS constraints); not a real design. -->

## Host plan

None.

## Approach

Build the CSV text in one module, then add the empty-list case.

## Files to change

| File | Change | ACs |
|---|---|---|
| `src/todos/export.js` | New: build the CSV text | EXPORT-CSV-AC01, EXPORT-CSV-AC02 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `node:test`, `node:assert` | Node 22+ | Node docs |

## New dependencies

None.

## Tasks

- [ ] 1.1 Write failing tests for the export (covers: EXPORT-CSV-AC01, EXPORT-CSV-AC02)
- [ ] 1.2 Build the CSV rows for a list; new pattern: first CSV output here (covers: EXPORT-CSV-AC01)
- [ ] 1.3 Header-only file for an empty list; reuse: the row builder of 1.2 (covers: EXPORT-CSV-AC02)
