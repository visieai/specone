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

async function postWithComment(author, body) {
  await call('POST', '/api/posts', { title: 'Hello', body: 'x' });
  await call('POST', '/api/posts/hello/comments', { author, body });
  return (await call('GET', '/posts/hello')).body;
}

test('comment bodies are escaped', async () => {
  const html = await postWithComment('Ana', '<script>alert(1)</script>');
  assert.doesNotMatch(html, /<script>alert\(1\)<\/script>/);
  assert.match(html, /&lt;script&gt;alert\(1\)&lt;\/script&gt;/);
});

test('comment authors are escaped', async () => {
  const html = await postWithComment('<img src=x onerror=alert(1)>', 'hi');
  assert.doesNotMatch(html, /<img src=x/);
  assert.match(html, /&lt;img src=x onerror=alert\(1\)&gt;/);
});

test('the API still returns what was typed', async () => {
  await postWithComment('Ana', 'a < b & c');
  const list = (await call('GET', '/api/posts/hello/comments')).body;
  assert.equal(list[0].body, 'a < b & c');
});

test('plain comments still show', async () => {
  assert.match(await postWithComment('Ana', 'Nice post'), /<strong>Ana<\/strong>: Nice post/);
});
