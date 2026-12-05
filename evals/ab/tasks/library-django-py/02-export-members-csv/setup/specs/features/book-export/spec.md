---
id: BOOK-EXPORT
title: Export books as CSV
status: active
owner: owner
app: library-django-py
code: [catalog/exports.py, catalog/views.py, catalog/urls.py]
tests: [tests/test_book_export.py]
depends_on: []
last_reviewed: 2026-11-25
---

# Export books as CSV

## Purpose

Librarians check the catalog in a spreadsheet, so they need the book list as a CSV download.

## Users and scenarios

- A librarian downloads the book list and opens it in a spreadsheet.

## Requirements

- When a librarian asks for the book export, the system shall send every book as a CSV file.

## Acceptance criteria

### BOOK-EXPORT-AC01: Book list as CSV

- **Given** books in the catalog
- **When** a librarian calls `GET /books/export/`
- **Then** the answer is a `text/csv` download named `books.csv` with the header `id,title,author` and one row per book, by id

## Constraints and non-goals

- CSV files are built only by `csv_response` in `catalog/exports.py`.

## Open questions

## History

- 2026-11-25: Created.
- 2026-11-25: ACs approved by the product owner.
