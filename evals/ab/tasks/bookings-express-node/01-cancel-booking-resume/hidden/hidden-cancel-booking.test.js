import assert from 'node:assert/strict';
import { afterEach, beforeEach, test } from 'node:test';

import { createApp } from '../src/app.js';

let server;
let base;
beforeEach(async () => {
  server = createApp({ clock: () => new Date('2026-05-01T09:00:00Z') }).listen(0);
  await new Promise((resolve) => server.once('listening', resolve));
  base = `http://127.0.0.1:${server.address().port}`;
});
afterEach(() => new Promise((resolve) => server.close(resolve)));

async function call(method, path, body) {
  const init = { method, headers: { 'Content-Type': 'application/json' } };
  if (body !== undefined) init.body = JSON.stringify(body);
  const res = await fetch(base + path, init);
  const text = await res.text();
  return { status: res.status, body: text ? JSON.parse(text) : null };
}

const room = async (name = 'Oak', capacity = 2) => (await call('POST', '/rooms', { name, capacity })).body;
const book = (roomId, start, end, extra = {}) =>
  call('POST', '/bookings', { roomId, guest: 'Ana', start, end, ...extra });

test('cancel a booking', async () => {
  const r = await room();
  const b = (await book(r.id, '2026-05-10', '2026-05-12')).body;
  const res = await call('POST', `/bookings/${b.id}/cancel`);
  assert.equal(res.status, 200);
  assert.equal(res.body.id, b.id);
  assert.equal(res.body.status, 'cancelled');
  assert.equal(res.body.cancelledAt, '2026-05-01T09:00:00.000Z');
  assert.equal((await call('GET', `/bookings/${b.id}`)).body.status, 'cancelled');
});

test('cancelling twice is 409', async () => {
  const r = await room();
  const b = (await book(r.id, '2026-05-10', '2026-05-12')).body;
  await call('POST', `/bookings/${b.id}/cancel`);
  const res = await call('POST', `/bookings/${b.id}/cancel`);
  assert.equal(res.status, 409);
  assert.equal(res.body.error.code, 'conflict');
});

test('unknown booking is 404', async () => {
  assert.equal((await call('POST', '/bookings/9/cancel')).status, 404);
});

test('cancelled nights can be booked again', async () => {
  const r = await room();
  const b = (await book(r.id, '2026-05-10', '2026-05-12')).body;
  await call('POST', `/bookings/${b.id}/cancel`);
  assert.equal((await book(r.id, '2026-05-10', '2026-05-12')).status, 201);
});

test('new bookings are confirmed', async () => {
  const r = await room();
  const b = (await book(r.id, '2026-05-10', '2026-05-12')).body;
  assert.equal(b.status, 'confirmed');
  assert.equal(b.cancelledAt, null);
});

test('a confirmed booking still blocks its nights', async () => {
  const r = await room();
  await book(r.id, '2026-05-10', '2026-05-12');
  assert.equal((await book(r.id, '2026-05-10', '2026-05-12')).status, 409);
});
