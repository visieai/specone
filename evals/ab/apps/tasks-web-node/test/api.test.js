import assert from 'node:assert/strict';
import { afterEach, beforeEach, describe, test } from 'node:test';

import { startServer } from './support/server.js';

let app;
beforeEach(async () => {
  app = await startServer({ clock: () => new Date('2026-05-01T09:00:00Z') });
});
afterEach(() => app.close());

describe('POST /api/tasks', () => {
  test('creates a task', async () => {
    const res = await app.request('POST', '/api/tasks', { title: '  Buy milk ', dueDate: '2026-05-03' });
    assert.equal(res.status, 201);
    const { id, title, done, dueDate, createdAt } = res.body;
    assert.deepEqual({ id, title, done, dueDate, createdAt }, {
      id: '1',
      title: 'Buy milk',
      done: false,
      dueDate: '2026-05-03',
      createdAt: '2026-05-01T09:00:00.000Z',
    });
  });

  test('due date is optional', async () => {
    const task = await app.createTask({ title: 'Someday' });
    assert.equal(task.dueDate, null);
  });

  test('rejects a missing title', async () => {
    const res = await app.request('POST', '/api/tasks', { dueDate: '2026-05-03' });
    assert.equal(res.status, 400);
    assert.equal(res.body.error.code, 'validation_error');
    assert.equal(res.body.error.field, 'title');
  });

  test('rejects an impossible due date', async () => {
    const res = await app.request('POST', '/api/tasks', { title: 'x', dueDate: '2026-02-30' });
    assert.equal(res.status, 400);
    assert.equal(res.body.error.field, 'dueDate');
  });

  test('rejects invalid JSON', async () => {
    const res = await app.request('POST', '/api/tasks', '{oops');
    assert.equal(res.status, 400);
    assert.equal(res.body.error.code, 'invalid_json');
  });
});

describe('reading tasks', () => {
  test('lists tasks in creation order', async () => {
    await app.createTask({ title: 'one' });
    await app.createTask({ title: 'two' });
    const res = await app.request('GET', '/api/tasks');
    assert.equal(res.status, 200);
    assert.deepEqual(res.body.map((t) => t.title), ['one', 'two']);
  });

  test('gets one task', async () => {
    const task = await app.createTask({ title: 'one' });
    const res = await app.request('GET', `/api/tasks/${task.id}`);
    assert.equal(res.status, 200);
    assert.deepEqual(res.body, task);
  });

  test('unknown task is 404', async () => {
    const res = await app.request('GET', '/api/tasks/999');
    assert.equal(res.status, 404);
    assert.equal(res.body.error.code, 'not_found');
  });
});

describe('PATCH /api/tasks/:id', () => {
  test('marks a task done', async () => {
    const task = await app.createTask({ title: 'one' });
    const res = await app.request('PATCH', `/api/tasks/${task.id}`, { done: true });
    assert.equal(res.status, 200);
    assert.equal(res.body.done, true);
    assert.equal(res.body.title, 'one');
  });

  test('rejects an empty update', async () => {
    const task = await app.createTask({ title: 'one' });
    const res = await app.request('PATCH', `/api/tasks/${task.id}`, {});
    assert.equal(res.status, 400);
    assert.equal(res.body.error.code, 'validation_error');
  });

  test('rejects read-only fields', async () => {
    const task = await app.createTask({ title: 'one' });
    const res = await app.request('PATCH', `/api/tasks/${task.id}`, { id: '7' });
    assert.equal(res.status, 400);
    assert.equal(res.body.error.field, 'id');
  });

  test('unknown task is 404', async () => {
    const res = await app.request('PATCH', '/api/tasks/999', { done: true });
    assert.equal(res.status, 404);
  });
});

describe('DELETE /api/tasks/:id', () => {
  test('deletes a task', async () => {
    const task = await app.createTask({ title: 'one' });
    assert.equal((await app.request('DELETE', `/api/tasks/${task.id}`)).status, 204);
    assert.equal((await app.request('GET', `/api/tasks/${task.id}`)).status, 404);
  });

  test('unknown task is 404', async () => {
    assert.equal((await app.request('DELETE', '/api/tasks/999')).status, 404);
  });
});

describe('routing', () => {
  test('unknown route is 404', async () => {
    const res = await app.request('GET', '/api/nothing');
    assert.equal(res.status, 404);
    assert.equal(res.body.error.code, 'not_found');
  });

  test('wrong method is 405 with Allow header', async () => {
    const res = await app.request('PUT', '/api/tasks');
    assert.equal(res.status, 405);
    assert.equal(res.headers.get('allow'), 'GET, POST');
  });
});
