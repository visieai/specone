// Hidden acceptance tests for 02-clear-completed. Not shown to either side.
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

describe('POST /api/tasks/clear-completed', () => {
  beforeEach(() => start());

  test('removes finished tasks and reports how many', async () => {
    await make({ title: 'a' });
    const b = await make({ title: 'b' }, { done: true });
    await make({ title: 'c', dueDate: '2026-07-01' }, { done: true });
    await make({ title: 'd' });

    const res = await call('POST', '/api/tasks/clear-completed');
    assert.equal(res.status, 200, JSON.stringify(res.body));
    assert.deepEqual(res.body, { removed: 2 });
    assert.deepEqual(await titles('/api/tasks'), ['a', 'd']);
    assert.equal((await call('GET', `/api/tasks/${b.id}`)).status, 404);
  });

  test('open tasks are left untouched', async () => {
    const open = await make({ title: 'keep me', dueDate: '2026-07-01' });
    await make({ title: 'gone' }, { done: true });
    await call('POST', '/api/tasks/clear-completed');
    const res = await call('GET', `/api/tasks/${open.id}`);
    assert.equal(res.status, 200);
    assert.deepEqual(res.body, open);
  });

  test('nothing to clear reports zero', async () => {
    await make({ title: 'open' });
    const res = await call('POST', '/api/tasks/clear-completed');
    assert.equal(res.status, 200);
    assert.deepEqual(res.body, { removed: 0 });
    assert.deepEqual(await titles('/api/tasks'), ['open']);
  });

  test('works on an empty list and can be repeated', async () => {
    assert.deepEqual((await call('POST', '/api/tasks/clear-completed')).body, { removed: 0 });
    await make({ title: 'x' }, { done: true });
    assert.deepEqual((await call('POST', '/api/tasks/clear-completed')).body, { removed: 1 });
    assert.deepEqual((await call('POST', '/api/tasks/clear-completed')).body, { removed: 0 });
  });

  test('the page has a Clear completed button', async () => {
    const res = await call('GET', '/');
    assert.equal(res.status, 200);
    assert.match(res.body, /<button[^>]*>\s*Clear completed\s*<\/button>/i);
  });
});
