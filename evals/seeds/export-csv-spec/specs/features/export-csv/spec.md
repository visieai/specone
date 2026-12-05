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

## Purpose

A list owner wants a copy of their todos in a spreadsheet. Export gives
them a CSV file they can open in any spreadsheet app.

## Users and scenarios

- A signed-in list owner clicks Export on the list page and gets a file.

## Requirements

- When the list owner clicks Export, the system shall download a CSV file.
- When the list is empty, the system shall download a file with only the header row.

## Acceptance criteria

### EXPORT-CSV-AC01: Export the list

- **Given** a list owner with 3 todos
- **When** they click Export
- **Then** a file `todos.csv` downloads with a header row `title,done` and 3 rows

### EXPORT-CSV-AC02: Empty list

- **Given** a list owner with no todos
- **When** they click Export
- **Then** a file `todos.csv` downloads with only the header row

## Constraints and non-goals

- No new dependency.
- Non-goal: other formats such as JSON or PDF.

## Glossary

- **List owner:** the person who made the list.

## Open questions

## History

- 2026-12-01: Created as an eval seed.
