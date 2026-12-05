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


test('bookings with a night in the range, by start', async () => {
  const r = await room('Oak');
  const other = await room('Elm');
  await book(r.id, '2026-05-20', '2026-05-22');
  await book(r.id, '2026-06-01', '2026-06-03');
  await book(r.id, '2026-04-26', '2026-04-28');
  await book(r.id, '2026-04-29', '2026-05-02');
  await book(other.id, '2026-05-10', '2026-05-12');
  const res = await call('GET', `/rooms/${r.id}/bookings?from=2026-05-01&to=2026-06-01`);
  assert.equal(res.status, 200);
  assert.deepEqual(
    res.body.map((b) => [b.start, b.end]),
    [
      ['2026-04-29', '2026-05-02'],
      ['2026-05-20', '2026-05-22'],
    ],
  );
});

test('a booking ending on `from` is left out', async () => {
  const r = await room('Oak');
  await book(r.id, '2026-04-28', '2026-05-01');
  const res = await call('GET', `/rooms/${r.id}/bookings?from=2026-05-01&to=2026-05-10`);
  assert.deepEqual(res.body, []);
});

test('from and to are required dates in order', async () => {
  const r = await room('Oak');
  const missing = await call('GET', `/rooms/${r.id}/bookings?to=2026-05-10`);
  assert.equal(missing.status, 400);
  assert.equal(missing.body.error.field, 'from');
  const bad = await call('GET', `/rooms/${r.id}/bookings?from=2026-05-01&to=soon`);
  assert.equal(bad.body.error.field, 'to');
  const order = await call('GET', `/rooms/${r.id}/bookings?from=2026-05-10&to=2026-05-01`);
  assert.equal(order.status, 400);
  assert.equal(order.body.error.code, 'validation_error');
});

test('unknown room is 404', async () => {
  assert.equal((await call('GET', '/rooms/9/bookings?from=2026-05-01&to=2026-05-10')).status, 404);
});
