import assert from 'node:assert/strict';
import { test } from 'node:test';

import { createStore } from '../src/store.js';

test('{AC:BOOK-CANCEL-01} the store marks a booking cancelled', () => {
  const store = createStore();
  const booking = store.addBooking({ roomId: 1, guest: 'Ana', start: '2026-05-10', end: '2026-05-12' });
  store.cancelBooking(booking.id, '2026-05-02T10:00:00.000Z');
  assert.equal(store.getBooking(booking.id).status, 'cancelled');
  assert.equal(store.getBooking(booking.id).cancelledAt, '2026-05-02T10:00:00.000Z');
});
