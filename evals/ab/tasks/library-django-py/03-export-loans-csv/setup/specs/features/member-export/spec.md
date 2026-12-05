---
id: MEMBER-EXPORT
title: Export members as CSV
status: active
owner: owner
app: library-django-py
code: [catalog/views.py, catalog/urls.py]
tests: [tests/test_member_export.py]
depends_on: [BOOK-EXPORT]
last_reviewed: 2026-11-27
---

# Export members as CSV

## Purpose

Librarians also need the member list in a spreadsheet, with how many books each member has.

## Users and scenarios

- A librarian downloads the member list to call members with many open loans.

## Requirements

- When a librarian asks for the member export, the system shall send every member as a CSV file.

## Acceptance criteria

### MEMBER-EXPORT-AC01: Member list as CSV

- **Given** members, some with open loans
- **When** a librarian calls `GET /members/export/`
- **Then** the answer is a `text/csv` download named `members.csv` with the header `id,name,email,open_loans` and one row per member; returned loans do not count

## Constraints and non-goals

- Reuses `csv_response` (patterns: CSV downloads).

## Open questions

## History

- 2026-11-27: Created.
- 2026-11-27: ACs approved by the product owner.
