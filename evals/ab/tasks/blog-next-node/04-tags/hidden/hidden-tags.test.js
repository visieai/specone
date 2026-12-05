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


const create = (title, tags) => call('POST', '/api/posts', { title, body: 'x', ...(tags ? { tags } : {}) });

test('tags are cleaned up', async () => {
  const res = await create('One', [' News ', 'news', 'JS']);
  assert.equal(res.status, 201);
  assert.deepEqual(res.body.tags, ['news', 'js']);
  assert.deepEqual((await call('GET', '/api/posts/one')).body.tags, ['news', 'js']);
});

test('tags are optional', async () => {
  assert.deepEqual((await create('One')).body.tags, []);
});

test('filter by tag', async () => {
  await create('One', ['news']);
  await create('Two', ['js']);
  await create('Three', ['news', 'js']);
  const res = await call('GET', '/api/posts?tag=News');
  assert.equal(res.status, 200);
  assert.deepEqual(res.body.map((p) => p.slug), ['three', 'one']);
  assert.deepEqual((await call('GET', '/api/posts?tag=none')).body, []);
  assert.equal((await call('GET', '/api/posts')).body.length, 3);
});

test('bad tags are 400', async () => {
  for (const tags of [['a b'], [''], ['x'.repeat(21)], ['a', 'b', 'c', 'd', 'e', 'f'], 'news', [1]]) {
    const res = await create('Bad', tags);
    assert.equal(res.status, 400, JSON.stringify(tags));
    assert.equal(typeof res.body.error, 'string');
  }
});

test('five tags are fine, counted after duplicates go', async () => {
  assert.equal((await create('Ok', ['a', 'b', 'c', 'd', 'e', 'A'])).status, 201);
});
