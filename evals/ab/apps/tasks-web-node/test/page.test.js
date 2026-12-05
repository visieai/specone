import assert from 'node:assert/strict';
import { test } from 'node:test';

import { escapeHtml, renderPage } from '../src/page.js';
import { startServer } from './support/server.js';

test('escapeHtml escapes markup', () => {
  assert.equal(escapeHtml('<b>"Tom" & \'Jerry\'</b>'), '&lt;b&gt;&quot;Tom&quot; &amp; &#39;Jerry&#39;&lt;/b&gt;');
});

test('empty list shows a placeholder', () => {
  assert.match(renderPage([]), /Nothing to do\./);
});

test('GET / renders tasks as HTML with titles escaped', async () => {
  const app = await startServer();
  try {
    await app.createTask({ title: '<script>alert(1)</script>', dueDate: '2026-06-01' });
    const res = await app.request('GET', '/');
    assert.equal(res.status, 200);
    assert.match(res.headers.get('content-type'), /text\/html/);
    assert.match(res.body, /&lt;script&gt;alert\(1\)&lt;\/script&gt;/);
    assert.match(res.body, /due 2026-06-01/);
  } finally {
    await app.close();
  }
});
