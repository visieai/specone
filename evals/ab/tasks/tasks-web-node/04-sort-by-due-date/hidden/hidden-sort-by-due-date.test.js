// Hidden acceptance tests for 04-sort-by-due-date. Not shown to either side.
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

describe('GET /api/tasks?sort=', () => {
  beforeEach(async () => {
    await start();
    await make({ title: 'a', dueDate: '2026-05-10' });
    await make({ title: 'b' });
    await make({ title: 'c', dueDate: '2026-05-01' }, { done: true });
    await make({ title: 'd', dueDate: '2026-05-10' });
    await make({ title: 'e', dueDate: null });
    await make({ title: 'f', dueDate: '2026-04-30' });
  });

  test('sort=dueDate: earliest first, ties in creation order, no due date last', async () => {
    assert.deepEqual(await titles('/api/tasks?sort=dueDate'), ['f', 'c', 'a', 'd', 'b', 'e']);
  });

  test('sort=-dueDate: latest first, no due date still last', async () => {
    assert.deepEqual(await titles('/api/tasks?sort=-dueDate'), ['a', 'd', 'c', 'f', 'b', 'e']);
  });

  test('without sort the order is unchanged', async () => {
    assert.deepEqual(await titles('/api/tasks'), ['a', 'b', 'c', 'd', 'e', 'f']);
  });

  test('sorting does not change the stored order', async () => {
    await titles('/api/tasks?sort=dueDate');
    assert.deepEqual(await titles('/api/tasks'), ['a', 'b', 'c', 'd', 'e', 'f']);
  });

  test('unknown sort values are rejected', async () => {
    for (const value of ['title', '', 'duedate', 'due_date', '+dueDate']) {
      await assertValidationError('GET', `/api/tasks?sort=${encodeURIComponent(value)}`);
    }
  });

  test('sort given twice is rejected', async () => {
    await assertValidationError('GET', '/api/tasks?sort=dueDate&sort=-dueDate');
  });
});

describe('sorting an empty list', () => {
  beforeEach(() => start());

  test('gives an empty list', async () => {
    assert.deepEqual(await titles('/api/tasks?sort=dueDate'), []);
  });
});
