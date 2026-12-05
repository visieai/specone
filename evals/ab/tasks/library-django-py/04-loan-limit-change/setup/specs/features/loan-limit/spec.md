---
id: LOAN-LIMIT
title: Loan limit
status: active
owner: owner
app: library-django-py
code: [catalog/services.py, library/settings.py]
tests: [tests/test_loan_limit.py]
depends_on: []
last_reviewed: 2026-11-20
---

# Loan limit

## Purpose

A member may only have a few books at home at once, so books stay available for others.

## Users and scenarios

- A member borrows books at the desk; the system says no when the member has too many.

## Requirements

- When a member with the maximum number of open loans borrows a book, the system shall refuse the loan.

## Acceptance criteria

### LOAN-LIMIT-AC01: At most 3 open loans

- **Given** a member with 3 open loans
- **When** the member borrows another book
- **Then** the answer is 409 with `{"error": "loan limit reached"}` and no loan is created

### LOAN-LIMIT-AC02: Returned books do not count

- **Given** a member with 3 loans, one of them returned
- **When** the member borrows another book
- **Then** the loan is created (201)

## Constraints and non-goals

- The limit is the setting `MAX_OPEN_LOANS` in `library/settings.py`.

## Open questions

## History

- 2026-11-20: Created.
- 2026-11-20: ACs approved by the product owner.
