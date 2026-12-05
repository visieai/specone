import assert from 'node:assert/strict';
import { afterEach, beforeEach, test } from 'node:test';

import { startServer } from './support.js';

let app;
beforeEach(async () => {
  app = await startServer();
});
afterEach(() => app.close());

test('health', async () => {
  assert.deepEqual((await app.request('GET', '/health')).body, { status: 'ok' });
});

test('create and get a room', async () => {
  const res = await app.request('POST', '/rooms', { name: ' Oak ', capacity: 2 });
  assert.equal(res.status, 201);
  assert.deepEqual(res.body, { id: 1, name: 'Oak', capacity: 2 });
  assert.deepEqual((await app.request('GET', '/rooms/1')).body, res.body);
});

test('list rooms', async () => {
  await app.room('Oak');
  await app.room('Elm');
  assert.equal((await app.request('GET', '/rooms')).body.length, 2);
});

test('room validation errors name the field', async () => {
  const res = await app.request('POST', '/rooms', { name: 'Oak', capacity: 0 });
  assert.equal(res.status, 400);
  assert.deepEqual(res.body.error.field, 'capacity');
  assert.equal(res.body.error.code, 'validation_error');
  const noName = await app.request('POST', '/rooms', { capacity: 2 });
  assert.equal(noName.body.error.field, 'name');
});

test('unknown room is 404', async () => {
  const res = await app.request('GET', '/rooms/9');
  assert.equal(res.status, 404);
  assert.equal(res.body.error.code, 'not_found');
});

test('bad JSON is 400', async () => {
  const res = await app.request('POST', '/rooms', '{oops');
  assert.equal(res.status, 400);
  assert.equal(res.body.error.code, 'invalid_json');
});

test('unknown route and wrong method', async () => {
  assert.equal((await app.request('GET', '/nope')).status, 404);
  const res = await app.request('DELETE', '/rooms');
  assert.equal(res.status, 405);
});
