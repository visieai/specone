---
id: BOOK-CANCEL
title: Cancel a booking
status: active
owner: owner
app: bookings
code: [src/store.js, src/routes/bookings.js]
tests: [test/cancel.test.js]
depends_on: []
last_reviewed: 2026-11-28
---

# Cancel a booking

## Purpose

Guests change plans. Staff need to cancel a booking so the room can be booked again.

## Users and scenarios

- A guest calls to cancel; staff cancel the booking and the nights are free again.

## Requirements

- When staff cancel a booking, the system shall mark it cancelled and free its nights.

## Acceptance criteria

### BOOK-CANCEL-AC01: Cancel a booking

- **Given** a confirmed booking
- **When** staff call `POST /bookings/:id/cancel`
- **Then** the answer is 200 with the booking, `status` `"cancelled"` and `cancelledAt` (the clock's time, ISO 8601)

### BOOK-CANCEL-AC02: Cancelling twice

- **Given** a cancelled booking
- **When** staff cancel it again
- **Then** the answer is 409 (`conflict`) and nothing changes; an unknown booking is 404

### BOOK-CANCEL-AC03: Cancelled nights are free

- **Given** a cancelled booking
- **When** someone books the same room for the same nights
- **Then** the booking is created (201)

### BOOK-CANCEL-AC04: New bookings are confirmed

- **Given** a new booking
- **When** it is created
- **Then** it has `status` `"confirmed"` and `cancelledAt` `null`

## Constraints and non-goals

- No refunds or emails.

## Open questions

## History

- 2026-11-28: Created.
- 2026-11-28: ACs approved by the product owner.
