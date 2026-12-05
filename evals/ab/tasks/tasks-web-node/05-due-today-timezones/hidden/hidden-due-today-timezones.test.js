// Hidden acceptance tests for 05-due-today-timezones. Not shown to either side.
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

async function seed() {
  await make({ title: 'A', dueDate: '2026-03-10' });
  await make({ title: 'B', dueDate: '2026-03-11' });
  await make({ title: 'C', dueDate: '2026-03-09' });
  await make({ title: 'D' });
  await make({ title: 'E', dueDate: '2026-03-10' }, { done: true });
  await make({ title: 'F', dueDate: '2026-03-11' }, { done: true });
}

describe('due=today late on 10 March UTC', () => {
  // 23:30 UTC: still the 10th in the Americas, already the 11th in Asia.
  beforeEach(async () => {
    await start({ clock: () => new Date('2026-03-10T23:30:00Z') });
    await seed();
  });

  test('defaults to UTC and returns only open tasks due that day', async () => {
    assert.deepEqual(await titles('/api/tasks?due=today'), ['A']);
    assert.deepEqual(await titles('/api/tasks?due=today&tz=UTC'), ['A']);
  });

  test('uses the given IANA time zone to decide what today is', async () => {
    assert.deepEqual(await titles('/api/tasks?due=today&tz=Asia/Tokyo'), ['B']);
    assert.deepEqual(await titles('/api/tasks?due=today&tz=America/Los_Angeles'), ['A']);
    assert.deepEqual(await titles(`/api/tasks?due=today&tz=${encodeURIComponent('Pacific/Kiritimati')}`), ['B']);
    assert.deepEqual(await titles('/api/tasks?due=today&tz=Pacific/Pago_Pago'), ['A']);
  });

  test('tasks without a due date, overdue tasks and done tasks are left out', async () => {
    const res = await call('GET', '/api/tasks?due=today&tz=Europe/London');
    assert.equal(res.status, 200);
    assert.deepEqual(res.body.map((t) => t.title), ['A']);
    assert.equal(res.body[0].done, false);
  });

  test('an unknown time zone is rejected', async () => {
    for (const tz of ['Mars/Olympus_Mons', '', 'not a zone']) {
      await assertValidationError('GET', `/api/tasks?due=today&tz=${encodeURIComponent(tz)}`);
    }
  });

  test('due values other than today are rejected', async () => {
    for (const due of ['tomorrow', '', 'TODAY', '2026-03-10']) {
      await assertValidationError('GET', `/api/tasks?due=${due}`);
    }
  });

  test('without due the list is unchanged', async () => {
    assert.deepEqual(await titles('/api/tasks'), ['A', 'B', 'C', 'D', 'E', 'F']);
  });
});

describe('due=today just after midnight UTC on 11 March', () => {
  // 02:00 UTC on the 11th is 22:00 on the 10th in New York (after the DST change on 8 March).
  beforeEach(async () => {
    await start({ clock: () => new Date('2026-03-11T02:00:00Z') });
    await seed();
  });

  test('UTC has moved on but New York has not', async () => {
    assert.deepEqual(await titles('/api/tasks?due=today'), ['B']);
    assert.deepEqual(await titles('/api/tasks?due=today&tz=America/New_York'), ['A']);
  });

  test('the time is read on each request, not at start-up', async () => {
    // Same server, same clock function: answer must not be cached from a previous call.
    assert.deepEqual(await titles('/api/tasks?due=today&tz=Asia/Kolkata'), ['B']);
    assert.deepEqual(await titles('/api/tasks?due=today&tz=America/Chicago'), ['A']);
  });
});

describe('due=today on an empty list', () => {
  beforeEach(() => start({ clock: () => new Date('2026-03-10T12:00:00Z') }));

  test('gives an empty list', async () => {
    assert.deepEqual(await titles('/api/tasks?due=today'), []);
  });
});
