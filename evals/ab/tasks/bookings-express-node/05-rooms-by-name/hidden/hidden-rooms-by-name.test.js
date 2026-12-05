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

test('rooms are listed by name, ignoring case', async () => {
  await room('oak');
  await room('Elm');
  await room('ash');
  const res = await call('GET', '/rooms');
  assert.deepEqual(res.body.map((r) => r.name), ['ash', 'Elm', 'oak']);
});

test('same names keep the older room first', async () => {
  await room('Oak', 2);
  await room('Ash', 2);
  await room('Oak', 4);
  assert.deepEqual((await call('GET', '/rooms')).body.map((r) => r.id), [2, 1, 3]);
});
