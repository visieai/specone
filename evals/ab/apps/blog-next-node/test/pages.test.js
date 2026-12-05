import assert from 'node:assert/strict';
import { afterEach, beforeEach, test } from 'node:test';

import { startServer } from './support.js';

let app;
beforeEach(async () => {
  app = await startServer();
});
afterEach(() => app.close());

test('home lists posts with links', async () => {
  await app.post('Hello there');
  const res = await app.request('GET', '/');
  assert.equal(res.status, 200);
  assert.match(res.body, /<a href="\/posts\/hello-there">Hello there<\/a>/);
});

test('post page shows the post and its comments', async () => {
  await app.post('Hello', 'Body text');
  await app.request('POST', '/api/posts/hello/comments', { author: 'Ana', body: 'Nice post' });
  const res = await app.request('GET', '/posts/hello');
  assert.equal(res.status, 200);
  assert.match(res.body, /<h1>Hello<\/h1>/);
  assert.match(res.body, /Body text/);
  assert.match(res.body, /<strong>Ana<\/strong>: Nice post/);
});

test('titles are escaped', async () => {
  const post = await app.post('Tom & <Jerry>');
  const res = await app.request('GET', `/posts/${encodeURIComponent(post.slug)}`);
  assert.match(res.body, /Tom &amp; &lt;Jerry&gt;/);
});

test('unknown pages are 404', async () => {
  assert.equal((await app.request('GET', '/posts/nope')).status, 404);
  assert.equal((await app.request('GET', '/nope')).status, 404);
});
