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


async function setup() {
  await call('POST', '/api/posts', { title: 'None', body: 'x' });
  await call('POST', '/api/posts', { title: 'One', body: 'x' });
  await call('POST', '/api/posts', { title: 'Two', body: 'x' });
  await call('POST', '/api/posts/one/comments', { author: 'A', body: 'b' });
  await call('POST', '/api/posts/two/comments', { author: 'A', body: 'b' });
  await call('POST', '/api/posts/two/comments', { author: 'B', body: 'c' });
}

test('the post list has comment counts', async () => {
  await setup();
  const posts = (await call('GET', '/api/posts')).body;
  assert.deepEqual(posts.map((p) => [p.slug, p.commentCount]), [['two', 2], ['one', 1], ['none', 0]]);
});

test('one post has its count', async () => {
  await setup();
  assert.equal((await call('GET', '/api/posts/two')).body.commentCount, 2);
});

test('the home page shows the counts', async () => {
  await setup();
  const html = (await call('GET', '/')).body;
  assert.match(html, /Two<\/a> \(2 comments\)/);
  assert.match(html, /One<\/a> \(1 comment\)/);
  assert.match(html, /None<\/a> \(0 comments\)/);
});
