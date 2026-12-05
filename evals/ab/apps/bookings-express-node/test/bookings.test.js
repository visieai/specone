import assert from 'node:assert/strict';
import { afterEach, beforeEach, test } from 'node:test';

import { startServer } from './support.js';

let app;
beforeEach(async () => {
  app = await startServer();
});
afterEach(() => app.close());

test('book a room', async () => {
  const room = await app.room();
  const res = await app.book({ roomId: room.id, start: '2026-05-10', end: '2026-05-12' });
  assert.equal(res.status, 201);
  const { id, roomId, guest, start, end, createdAt } = res.body;
  assert.deepEqual({ id, roomId, guest, start, end, createdAt }, {
    id: 1,
    roomId: 1,
    guest: 'Ana',
    start: '2026-05-10',
    end: '2026-05-12',
    createdAt: '2026-05-01T09:00:00.000Z',
  });
  assert.deepEqual((await app.request('GET', '/bookings/1')).body, res.body);
  assert.equal((await app.request('GET', '/bookings')).body.length, 1);
});

test('overlapping booking is 409', async () => {
  const room = await app.room();
  await app.book({ roomId: room.id, start: '2026-05-10', end: '2026-05-14' });
  const res = await app.book({ roomId: room.id, start: '2026-05-12', end: '2026-05-16' });
  assert.equal(res.status, 409);
  assert.equal(res.body.error.code, 'conflict');
});

test('other rooms are free', async () => {
  const oak = await app.room('Oak');
  const elm = await app.room('Elm');
  await app.book({ roomId: oak.id, start: '2026-05-10', end: '2026-05-14' });
  assert.equal((await app.book({ roomId: elm.id, start: '2026-05-10', end: '2026-05-14' })).status, 201);
});

test('missing fields are 400', async () => {
  assert.equal((await app.book({ start: '2026-05-10', end: '2026-05-12' })).status, 400);
  const room = await app.room();
  assert.equal((await app.book({ roomId: room.id, guest: '', start: '2026-05-10', end: '2026-05-12' })).status, 400);
  assert.equal((await app.book({ roomId: room.id, start: '2026-05-12', end: '2026-05-10' })).status, 400);
});

test('unknown room or booking is 404', async () => {
  assert.equal((await app.book({ roomId: 7, start: '2026-05-10', end: '2026-05-12' })).status, 404);
  assert.equal((await app.request('GET', '/bookings/9')).status, 404);
});
