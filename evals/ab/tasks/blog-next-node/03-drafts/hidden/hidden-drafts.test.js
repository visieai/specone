import assert from 'node:assert/strict';
import { afterEach, beforeEach, test } from 'node:test';

import { setClock } from '../lib/clock.js';
import { resetDb } from '../lib/db.js';
import { createServer } from '../lib/next-mini.js';

let server;
let base;
beforeEach(async () => {
  resetDb();
  setClock(() => new Date('2026-05-01T09:00:00Z'));
  server = (await createServer()).listen(0);
  await new Promise((resolve) => server.once('listening', resolve));
  base = `http://127.0.0.1:${server.address().port}`;
});
afterEach(() => new Promise((resolve) => server.close(resolve)));

async function call(method, path, body) {
  const init = { method, headers: { 'Content-Type': 'application/json' } };
  if (body !== undefined) init.body = JSON.stringify(body);
  const res = await fetch(base + path, init);
  const text = await res.text();
  const json = res.headers.get('content-type')?.startsWith('application/json');
  return { status: res.status, body: json ? JSON.parse(text) : text };
}


const create = (fields) => call('POST', '/api/posts', { body: 'x', ...fields });

test('posts are published by default', async () => {
  const res = await create({ title: 'Live' });
  assert.equal(res.status, 201);
  assert.equal(res.body.status, 'published');
  assert.equal(res.body.publishedAt, '2026-05-01T09:00:00.000Z');
});

test('a draft is saved but hidden from readers', async () => {
  const res = await create({ title: 'Secret', status: 'draft' });
  assert.equal(res.status, 201);
  assert.equal(res.body.status, 'draft');
  assert.equal(res.body.publishedAt, null);
  assert.deepEqual((await call('GET', '/api/posts')).body, []);
  assert.equal((await call('GET', '/api/posts/secret')).status, 404);
  assert.equal((await call('GET', '/posts/secret')).status, 404);
  assert.doesNotMatch((await call('GET', '/')).body, /Secret/);
});

test('drafts have no comments for readers', async () => {
  await create({ title: 'Secret', status: 'draft' });
  assert.equal((await call('GET', '/api/posts/secret/comments')).status, 404);
  assert.equal((await call('POST', '/api/posts/secret/comments', { author: 'A', body: 'b' })).status, 404);
});

test('authors list their drafts', async () => {
  await create({ title: 'Live' });
  await create({ title: 'Secret', status: 'draft' });
  const drafts = await call('GET', '/api/posts?status=draft');
  assert.deepEqual(drafts.body.map((p) => p.slug), ['secret']);
  assert.deepEqual((await call('GET', '/api/posts')).body.map((p) => p.slug), ['live']);
  assert.equal((await call('GET', '/api/posts?status=gone')).status, 400);
});

test('publishing a draft', async () => {
  await create({ title: 'Secret', status: 'draft' });
  setClock(() => new Date('2026-05-03T12:00:00Z'));
  const res = await call('POST', '/api/posts/secret/publish');
  assert.equal(res.status, 200);
  assert.equal(res.body.status, 'published');
  assert.equal(res.body.publishedAt, '2026-05-03T12:00:00.000Z');
  assert.equal((await call('GET', '/api/posts/secret')).status, 200);
  assert.equal((await call('GET', '/posts/secret')).status, 200);
  assert.match((await call('GET', '/')).body, /Secret/);
});

test('publishing twice is 409, unknown is 404', async () => {
  await create({ title: 'Live' });
  assert.equal((await call('POST', '/api/posts/live/publish')).status, 409);
  assert.equal((await call('POST', '/api/posts/nope/publish')).status, 404);
});

test('an unknown status is 400', async () => {
  const res = await create({ title: 'Odd', status: 'archived' });
  assert.equal(res.status, 400);
  assert.equal(typeof res.body.error, 'string');
});
