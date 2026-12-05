---
id: EXPORT-CSV
title: Export todos as CSV
status: draft
owner: eval-owner
app: proj
code: [src/todos/]
tests: [src/todos/]
depends_on: []
last_reviewed: 2026-12-01
---

# Export todos as CSV

<!-- Made up for the evals (QA-MASS constraints); not a real product spec. -->
<!-- Weak on purpose: vague words, no failure case, no non-goals, no Glossary. -->

## Purpose

Export should work properly and be fast for users.

## Users and scenarios

- A user exports their todos.

## Requirements

- When a user exports, the system shall make a file.

## Acceptance criteria

### EXPORT-CSV-AC01: Export works

- **Given** some todos
- **When** the user exports
- **Then** the export works properly and is fast

### EXPORT-CSV-AC02: File is good

- **Given** an export
- **When** it finishes
- **Then** the file is easy to use

## Constraints and non-goals

- No new dependency.

## Open questions

- [ ] Should done todos be in the file?

## History

- 2026-12-01: Created as an eval seed.
