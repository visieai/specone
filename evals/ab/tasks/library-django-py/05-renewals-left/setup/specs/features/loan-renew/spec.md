---
id: LOAN-RENEW
title: Renew a loan
status: active
owner: owner
app: library-django-py
code: [catalog/services.py, catalog/views.py, library/settings.py]
tests: [tests/test_renew.py]
depends_on: []
last_reviewed: 2026-11-18
---

# Renew a loan

## Purpose

Members who need a book longer can renew the loan instead of returning it, a limited number of times.

## Users and scenarios

- A member renews a loan before it is due.

## Requirements

- When a member renews an open loan, the system shall move the due date.
- When a loan has been renewed twice, or is overdue, the system shall refuse to renew it.

## Acceptance criteria

### LOAN-RENEW-AC01: Renewing moves the due date by 14 days

- **Given** an open loan that is not overdue
- **When** the member calls `POST /loans/<id>/renew/`
- **Then** the due date moves 14 days later and `renewals` goes up by 1

### LOAN-RENEW-AC02: At most 2 renewals

- **Given** a loan renewed twice
- **When** the member renews it again
- **Then** the answer is 409 with `{"error": "renewal limit reached"}` and the loan does not change

### LOAN-RENEW-AC03: Overdue loans cannot be renewed

- **Given** an overdue loan
- **When** the member renews it
- **Then** the answer is 409 with `{"error": "loan is overdue"}`

## Constraints and non-goals

- The numbers are settings in `library/settings.py`.

## Open questions

## History

- 2026-11-18: Created.
- 2026-11-18: ACs approved by the product owner.
