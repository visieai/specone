import assert from 'node:assert/strict';
import { afterEach, beforeEach, test } from 'node:test';

import { startServer } from './support.js';

let app;
beforeEach(async () => {
  app = await startServer();
});
afterEach(() => app.close());

test('health', async () => {
  assert.deepEqual((await app.request('GET', '/api/health')).body, { status: 'ok' });
});

test('create a post', async () => {
  const res = await app.request('POST', '/api/posts', { title: ' My first post ', body: 'Hi' });
  assert.equal(res.status, 201);
  const { slug, title, body, createdAt } = res.body;
  assert.deepEqual({ slug, title, body, createdAt }, {
    slug: 'my-first-post',
    title: 'My first post',
    body: 'Hi',
    createdAt: '2026-05-01T09:00:00.000Z',
  });
  assert.deepEqual((await app.request('GET', '/api/posts/my-first-post')).body, res.body);
});

test('list posts, newest first', async () => {
  await app.post('First');
  await app.post('Second');
  assert.deepEqual((await app.request('GET', '/api/posts')).body.map((p) => p.title), ['Second', 'First']);
});

test('missing title is 400', async () => {
  const res = await app.request('POST', '/api/posts', { body: 'x' });
  assert.deepEqual([res.status, res.body], [400, { error: 'title is required' }]);
});

test('duplicate slug is 409', async () => {
  await app.post('Same');
  assert.equal((await app.request('POST', '/api/posts', { title: 'same', body: 'x' })).status, 409);
});

test('unknown post is 404', async () => {
  assert.equal((await app.request('GET', '/api/posts/nope')).status, 404);
});

test('bad JSON is 400 and wrong method is 405', async () => {
  assert.equal((await app.request('POST', '/api/posts', '{oops')).status, 400);
  assert.equal((await app.request('DELETE', '/api/posts')).status, 405);
});

test('comments', async () => {
  await app.post('Post');
  const res = await app.request('POST', '/api/posts/post/comments', { author: 'Ana', body: 'Nice' });
  assert.equal(res.status, 201);
  assert.equal(res.body.author, 'Ana');
  assert.equal((await app.request('GET', '/api/posts/post/comments')).body.length, 1);
  assert.equal((await app.request('POST', '/api/posts/post/comments', { author: 'Ana' })).status, 400);
  assert.equal((await app.request('GET', '/api/posts/nope/comments')).status, 404);
});
