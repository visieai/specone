// Test helper: a fresh database, a fixed clock and the app on a free port.
import { setClock } from '../lib/clock.js';
import { resetDb } from '../lib/db.js';
import { createServer } from '../lib/next-mini.js';

export async function startServer() {
  resetDb();
  setClock(() => new Date('2026-05-01T09:00:00Z'));
  const server = (await createServer()).listen(0);
  await new Promise((resolve) => server.once('listening', resolve));
  const base = `http://127.0.0.1:${server.address().port}`;
  async function request(method, path, body) {
    const init = { method, headers: {} };
    if (body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = typeof body === 'string' ? body : JSON.stringify(body);
    }
    const res = await fetch(base + path, init);
    const text = await res.text();
    const json = res.headers.get('content-type')?.startsWith('application/json');
    return { status: res.status, body: json ? JSON.parse(text) : text };
  }
  const post = async (title, body = 'Text') => (await request('POST', '/api/posts', { title, body })).body;
  const close = () => new Promise((resolve) => server.close(resolve));
  return { request, post, close };
}
