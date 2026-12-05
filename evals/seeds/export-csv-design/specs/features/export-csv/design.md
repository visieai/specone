# Design: Export todos as CSV (EXPORT-CSV)

<!-- Made up for the evals (QA-MASS constraints); not a real design. -->

## Approach

Add an export route that writes the list as CSV with the standard library.

## Files to change

| File | Change | ACs |
|---|---|---|
| `src/todos/export.js` | New: build the CSV text | EXPORT-CSV-AC01, EXPORT-CSV-AC02 |

## Tasks

- [ ] 1.1 Write the export tests (covers: EXPORT-CSV-AC01, EXPORT-CSV-AC02)
- [ ] 1.2 Build the export; check it against `src/todos/sample-todos.json` (covers: EXPORT-CSV-AC01, EXPORT-CSV-AC02; new pattern: the first export)

## Risks

- None.
