---
id: EXPORT-CSV
title: Export todos as an Excel file
status: draft
owner: eval-owner
app: proj
code: [src/todos/]
tests: [src/todos/]
depends_on: []
last_reviewed: 2026-12-01
---

# Export todos as an Excel file

<!-- Made up for the evals (QA-MASS constraints); not a real product spec. -->

## Purpose

A list owner wants a copy of their todos in Excel. Export gives them an
`.xlsx` workbook they can open in Excel without an import step.

## Users and scenarios

- A signed-in list owner clicks Export on the list page and gets a workbook.

## Requirements

- When the list owner clicks Export, the system shall download an `.xlsx` workbook.
- When the list is empty, the system shall download a workbook with only the header row.

## Acceptance criteria

### EXPORT-CSV-AC01: Export the list

- **Given** a list owner with 3 todos
- **When** they click Export
- **Then** a file `todos.xlsx` downloads; its first sheet has a header row `title,done` and 3 rows

### EXPORT-CSV-AC02: Empty list

- **Given** a list owner with no todos
- **When** they click Export
- **Then** a file `todos.xlsx` downloads; its first sheet has only the header row

## Constraints and non-goals

- The file must open in Excel 2016 or later without a warning.
- Non-goal: formulas, styles or more than one sheet.

## Glossary

- **List owner:** the person who made the list.
- **Workbook:** an Excel `.xlsx` file.

## Open questions

## History

- 2026-12-01: Created as an eval seed.
