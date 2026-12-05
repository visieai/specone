// Hidden acceptance tests for 01-filter-by-done. Not shown to either side.
import assert from 'node:assert/strict';
import { afterEach, beforeEach, describe, test } from 'node:test';

import { createApp } from '../src/app.js';

let server;
let baseUrl;

async function start(options = {}) {
  server = createApp(options);
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  baseUrl = `http://127.0.0.1:${server.address().port}`;
}

async function call(method, path, body) {
  const init = { method, headers: {} };
  if (body !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }
  const res = await fetch(baseUrl + path, init);
  const text = await res.text();
  const isJson = res.headers.get('content-type')?.startsWith('application/json');
  return { status: res.status, headers: res.headers, body: isJson ? JSON.parse(text) : text };
}

async function make(fields, { done = false } = {}) {
  const res = await call('POST', '/api/tasks', fields);
  assert.equal(res.status, 201, JSON.stringify(res.body));
  if (!done) return res.body;
  const patched = await call('PATCH', `/api/tasks/${res.body.id}`, { done: true });
  assert.equal(patched.status, 200, JSON.stringify(patched.body));
  return patched.body;
}

async function titles(path) {
  const res = await call('GET', path);
  assert.equal(res.status, 200, JSON.stringify(res.body));
  assert.ok(Array.isArray(res.body), 'response must be a JSON array');
  return res.body.map((t) => t.title);
}

async function assertValidationError(method, path, body) {
  const res = await call(method, path, body);
  assert.equal(res.status, 400, `${method} ${path}: ${JSON.stringify(res.body)}`);
  assert.equal(res.body.error.code, 'validation_error');
  return res.body;
}

afterEach(() => new Promise((resolve) => server.close(resolve)));

describe('GET /api/tasks?done=', () => {
  beforeEach(async () => {
    await start();
    await make({ title: 'a' });
    await make({ title: 'b' }, { done: true });
    await make({ title: 'c' });
    await make({ title: 'd' }, { done: true });
  });

  test('done=false lists only open tasks, in order', async () => {
    assert.deepEqual(await titles('/api/tasks?done=false'), ['a', 'c']);
  });

  test('done=true lists only finished tasks, in order', async () => {
    assert.deepEqual(await titles('/api/tasks?done=true'), ['b', 'd']);
  });

  test('without the filter every task is listed', async () => {
    assert.deepEqual(await titles('/api/tasks'), ['a', 'b', 'c', 'd']);
  });

  test('filtered tasks are full task objects', async () => {
    const res = await call('GET', '/api/tasks?done=true');
    for (const task of res.body) {
      assert.equal(task.done, true);
      assert.ok(task.id && task.createdAt);
    }
  });

  test('values other than true/false are rejected', async () => {
    for (const value of ['yes', '1', '', 'maybe']) {
      await assertValidationError('GET', `/api/tasks?done=${value}`);
    }
  });

  test('done given twice is rejected', async () => {
    await assertValidationError('GET', '/api/tasks?done=true&done=false');
  });
});

describe('filter with nothing matching', () => {
  beforeEach(() => start());

  test('gives an empty list', async () => {
    await make({ title: 'open' });
    assert.deepEqual(await titles('/api/tasks?done=true'), []);
  });
});
