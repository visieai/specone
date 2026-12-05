---
id: PWRESET
title: Users can reset a forgotten password
status: active
owner: eval-owner
app: proj
code: [app/pwreset.py]
tests: [testsuite/]
depends_on: []
last_reviewed: 2026-11-30
---

# Users can reset a forgotten password

<!-- Made up for the evals (QA-MASS constraints); not a real product spec. -->

## Purpose

People who forget their password need a safe way back into their account.
A reset link sent to their own address lets them set a new password.

## Users and scenarios

- A user who forgot the password asks for a reset link and sets a new one.

## Requirements

- When a user asks for a reset, the system shall send a reset link to that user's address.
- When the user opens the link with a new password, the system shall change the password.

## Acceptance criteria

### PWRESET-AC01: Reset link sent to the user

- **Given** a user with the address `ann@example.test`
- **When** a reset is asked for that address
- **Then** one reset link is sent to `ann@example.test` and to no other address

### PWRESET-AC02: Reset with a valid link

- **Given** a reset link sent to a user
- **When** the user opens it with a new password
- **Then** the user's password is the new password

## Constraints and non-goals

- No new dependency.
- Non-goal: password strength rules.

## Open questions

## History

- 2026-11-30: Created as an eval seed.
- 2026-11-30: Done (quick lane); change note changes/2026-11-30-pwreset.md.
