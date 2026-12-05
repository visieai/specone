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

test('a booking can start on the day the previous one ends', async () => {
  const r = await room();
  await book(r.id, '2026-05-10', '2026-05-12');
  assert.equal((await book(r.id, '2026-05-12', '2026-05-14')).status, 201);
});

test('a booking can end on the day the next one starts', async () => {
  const r = await room();
  await book(r.id, '2026-05-12', '2026-05-14');
  assert.equal((await book(r.id, '2026-05-10', '2026-05-12')).status, 201);
});

test('shared nights are still refused', async () => {
  const r = await room();
  await book(r.id, '2026-05-10', '2026-05-14');
  for (const [start, end] of [
    ['2026-05-10', '2026-05-14'],
    ['2026-05-11', '2026-05-12'],
    ['2026-05-08', '2026-05-11'],
    ['2026-05-13', '2026-05-20'],
    ['2026-05-01', '2026-05-30'],
  ]) {
    assert.equal((await book(r.id, start, end)).status, 409, `${start}..${end}`);
  }
});
