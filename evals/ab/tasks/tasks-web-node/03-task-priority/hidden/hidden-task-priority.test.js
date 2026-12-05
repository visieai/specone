// Hidden acceptance tests for 03-task-priority. Not shown to either side.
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

describe('task priority', () => {
  beforeEach(() => start());

  test('new tasks default to normal priority', async () => {
    const task = await make({ title: 'plain' });
    assert.equal(task.priority, 'normal');
    assert.equal((await call('GET', `/api/tasks/${task.id}`)).body.priority, 'normal');
  });

  test('priority can be set on create', async () => {
    assert.equal((await make({ title: 'h', priority: 'high' })).priority, 'high');
    assert.equal((await make({ title: 'l', priority: 'low' })).priority, 'low');
    assert.equal((await make({ title: 'n', priority: 'normal' })).priority, 'normal');
  });

  test('every listed task has a priority', async () => {
    await make({ title: 'a', priority: 'high' });
    await make({ title: 'b' });
    const res = await call('GET', '/api/tasks');
    assert.deepEqual(res.body.map((t) => t.priority), ['high', 'normal']);
  });

  test('invalid priority on create is rejected', async () => {
    for (const priority of ['urgent', '', 3, null, true, ['high']]) {
      const body = await assertValidationError('POST', '/api/tasks', { title: 'x', priority });
      assert.equal(body.error.field, 'priority');
    }
    assert.deepEqual(await titles('/api/tasks'), []);
  });

  test('priority can be changed with PATCH', async () => {
    const task = await make({ title: 'x' });
    const res = await call('PATCH', `/api/tasks/${task.id}`, { priority: 'low' });
    assert.equal(res.status, 200, JSON.stringify(res.body));
    assert.equal(res.body.priority, 'low');
    assert.equal(res.body.title, 'x');
    assert.equal((await call('GET', `/api/tasks/${task.id}`)).body.priority, 'low');
  });

  test('other PATCH changes keep the priority', async () => {
    const task = await make({ title: 'x', priority: 'high' });
    const res = await call('PATCH', `/api/tasks/${task.id}`, { done: true });
    assert.equal(res.body.priority, 'high');
  });

  test('invalid priority on PATCH is rejected and nothing changes', async () => {
    const task = await make({ title: 'x', priority: 'high' });
    const body = await assertValidationError('PATCH', `/api/tasks/${task.id}`, { priority: 'urgent', title: 'y' });
    assert.equal(body.error.field, 'priority');
    const now = (await call('GET', `/api/tasks/${task.id}`)).body;
    assert.equal(now.priority, 'high');
    assert.equal(now.title, 'x');
  });

  test('PATCH on an unknown task is still 404', async () => {
    const res = await call('PATCH', '/api/tasks/999', { priority: 'low' });
    assert.equal(res.status, 404);
  });
});
