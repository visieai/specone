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

test('punctuation does not end up in the slug', async () => {
  const res = await call('POST', '/api/posts', { title: 'Hello, World!', body: 'x' });
  assert.equal(res.status, 201);
  assert.equal(res.body.slug, 'hello-world');
  assert.equal((await call('GET', '/posts/hello-world')).status, 200);
});

test('runs of spaces and dashes become one dash', async () => {
  const res = await call('POST', '/api/posts', { title: '  Many   spaces -- and dashes ', body: 'x' });
  assert.equal(res.body.slug, 'many-spaces-and-dashes');
});

test('the home page link opens the post', async () => {
  await call('POST', '/api/posts', { title: 'Why? Because.', body: 'x' });
  const home = await call('GET', '/');
  const href = /href="([^"]+)"/.exec(home.body)[1];
  assert.equal(href, '/posts/why-because');
  assert.equal((await call('GET', href)).status, 200);
});

test('plain titles keep working', async () => {
  assert.equal((await call('POST', '/api/posts', { title: 'My first post', body: 'x' })).body.slug, 'my-first-post');
});
