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

test('guests are stored', async () => {
  const r = await room('Oak', 3);
  const res = await book(r.id, '2026-05-10', '2026-05-12', { guests: 3 });
  assert.equal(res.status, 201);
  assert.equal(res.body.guests, 3);
  assert.equal((await call('GET', `/bookings/${res.body.id}`)).body.guests, 3);
});

test('guests default to 1', async () => {
  const r = await room();
  assert.equal((await book(r.id, '2026-05-10', '2026-05-12')).body.guests, 1);
});

test('more guests than the capacity is a validation error', async () => {
  const r = await room('Oak', 2);
  const res = await book(r.id, '2026-05-10', '2026-05-12', { guests: 3 });
  assert.equal(res.status, 400);
  assert.equal(res.body.error.code, 'validation_error');
  assert.equal(res.body.error.field, 'guests');
});

test('guests must be a whole number from 1', async () => {
  const r = await room('Oak', 4);
  for (const guests of [0, -1, 1.5, '2', null]) {
    const res = await book(r.id, '2026-05-10', '2026-05-12', { guests });
    assert.equal(res.status, 400, `guests=${guests}`);
    assert.equal(res.body.error.field, 'guests');
  }
});
