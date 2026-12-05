---
id: BOOK-OVERLAP
title: No double bookings
status: active
owner: owner
app: bookings
code: [src/routes/bookings.js]
tests: [test/overlap.test.js]
depends_on: []
last_reviewed: 2026-11-15
---

# No double bookings

## Purpose

A room can hold one booking per night. The guest leaves on the `end` day,
so the next guest can arrive that same day.

## Users and scenarios

- Staff book a room; the system refuses nights that are already taken.

## Requirements

- When a booking would share a night with another booking of the same room, the system shall refuse it.

## Acceptance criteria

### BOOK-OVERLAP-AC01: Shared nights are refused

- **Given** a booking of a room from `start` to `end`
- **When** someone books the same room for a range that shares at least one night
- **Then** the answer is 409 (`conflict`)

### BOOK-OVERLAP-AC02: Back-to-back bookings are fine

- **Given** a booking of a room ending on day D
- **When** someone books the same room starting on day D (or ending on the first one's start day)
- **Then** the booking is created (201): `end` is the check-out day, not a night

## Constraints and non-goals

- Ranges are half-open: `[start, end)`.

## Open questions

## History

- 2026-11-15: Created.
- 2026-11-15: ACs approved by the product owner.
