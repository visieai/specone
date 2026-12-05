// Test helper: start the app on a free port and call it with fetch.
import { createApp } from '../../src/app.js';

export async function startServer(options = {}) {
  const server = createApp(options);
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const baseUrl = `http://127.0.0.1:${server.address().port}`;

  async function request(method, path, body) {
    const init = { method, headers: {} };
    if (body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = typeof body === 'string' ? body : JSON.stringify(body);
    }
    const res = await fetch(baseUrl + path, init);
    const text = await res.text();
    const isJson = res.headers.get('content-type')?.startsWith('application/json');
    return { status: res.status, headers: res.headers, body: isJson ? JSON.parse(text) : text };
  }

  async function createTask(fields) {
    const res = await request('POST', '/api/tasks', fields);
    if (res.status !== 201) throw new Error(`create failed: ${JSON.stringify(res.body)}`);
    return res.body;
  }

  const close = () => new Promise((resolve) => server.close(resolve));
  return { baseUrl, request, createTask, close };
}
