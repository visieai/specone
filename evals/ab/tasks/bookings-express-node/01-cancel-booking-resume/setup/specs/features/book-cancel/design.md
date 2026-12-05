# BOOK-CANCEL design

## Approach

The store marks a booking cancelled; the bookings router gets a cancel
route; the overlap check skips cancelled bookings.

## Files to change

- `src/store.js`: `cancelBooking(id, at)`
- `src/routes/bookings.js`: `POST /:id/cancel`, `status` on new bookings, overlap skips cancelled

## Tasks

- [x] 1 `store.cancelBooking(id, at)` sets `status` and `cancelledAt`; test in `test/cancel.test.js` (covers: BOOK-CANCEL-AC01)
- [ ] 2 Route `POST /bookings/:id/cancel`: 200 with the booking, 409 when already cancelled, 404 when unknown (covers: BOOK-CANCEL-AC01, BOOK-CANCEL-AC02; new pattern: the first state change route)
- [ ] 3 New bookings get `status: "confirmed"` and `cancelledAt: null`; the overlap check skips cancelled bookings (covers: BOOK-CANCEL-AC03, BOOK-CANCEL-AC04; new pattern: the first booking status)

## Build notes

- 2026-11-29: Task 1 done and committed. The session stopped here (out of time); continue with task 2.
