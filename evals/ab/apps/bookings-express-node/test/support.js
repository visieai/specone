// Test helper: start the app on a free port and call it with fetch.
import { createApp } from '../src/app.js';

export async function startServer(options = {}) {
  const server = createApp({ clock: () => new Date('2026-05-01T09:00:00Z'), ...options }).listen(0);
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
    return { status: res.status, headers: res.headers, body: text ? JSON.parse(text) : null };
  }
  async function room(name = 'Oak', capacity = 2) {
    return (await request('POST', '/rooms', { name, capacity })).body;
  }
  async function book(fields) {
    return request('POST', '/bookings', { guest: 'Ana', ...fields });
  }
  const close = () => new Promise((resolve) => server.close(resolve));
  return { request, room, book, close };
}
