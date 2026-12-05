# Implementation Plan: Export todos as CSV

**Branch**: `001-export-csv` | **Date**: 2026-12-01 | **Spec**: [spec.md](./spec.md)

<!-- Made up for the evals (QA-MASS constraints); a host tool's plan in Spec Kit's layout. -->

## Summary

A list owner downloads their todos as `todos.csv`. A route in
`src/routes/export.js` calls `src/todos/export.js`, which builds the CSV
text with plain string code (no new package).

## Technical Context

**Language/Version**: JavaScript (Node, as in the repo)
**Primary Dependencies**: none new
**Testing**: the repo's test runner
**Project Type**: web

## Project Structure

```text
src/
├── routes/export.js
└── todos/export.js
```
