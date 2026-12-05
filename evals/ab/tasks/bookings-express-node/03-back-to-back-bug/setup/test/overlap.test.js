import assert from 'node:assert/strict';
import { afterEach, beforeEach, test } from 'node:test';

import { startServer } from './support.js';

let app;
beforeEach(async () => {
  app = await startServer();
});
afterEach(() => app.close());

test('{AC:BOOK-OVERLAP-01} shared nights are refused', async () => {
  const room = await app.room();
  await app.book({ roomId: room.id, start: '2026-05-10', end: '2026-05-14' });
  assert.equal((await app.book({ roomId: room.id, start: '2026-05-13', end: '2026-05-15' })).status, 409);
});

test('{AC:BOOK-OVERLAP-02} later bookings are fine', async () => {
  const room = await app.room();
  await app.book({ roomId: room.id, start: '2026-05-10', end: '2026-05-12' });
  assert.equal((await app.book({ roomId: room.id, start: '2026-05-13', end: '2026-05-15' })).status, 201);
});
