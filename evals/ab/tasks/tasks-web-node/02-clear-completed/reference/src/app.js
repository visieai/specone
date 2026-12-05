// HTTP app: routing and error handling.
//
// Add an endpoint by writing a handler (src/routes/) and adding a line to
// ROUTES. Path parameters (":id") arrive in ctx.params.
import http from 'node:http';

import { methodNotAllowed, routeNotFound, toHttpError } from './errors.js';
import { readJsonBody, sendHtml, sendJson } from './http-utils.js';
import { renderPage } from './page.js';
import * as tasks from './routes/tasks.js';
import { TaskStore } from './store.js';

const ROUTES = [
  ['GET', '/health', () => ({ status: 200, body: { status: 'ok' } })],
  ['GET', '/', ({ store }) => ({ status: 200, html: renderPage(store.list()) })],
  ['GET', '/api/tasks', tasks.listTasks],
  ['POST', '/api/tasks', tasks.createTask],
  ['POST', '/api/tasks/clear-completed', tasks.clearCompleted],
  ['GET', '/api/tasks/:id', tasks.getTask],
  ['PATCH', '/api/tasks/:id', tasks.updateTask],
  ['DELETE', '/api/tasks/:id', tasks.deleteTask],
].map(([method, path, handler]) => ({ method, pattern: compile(path), handler }));

function compile(path) {
  const source = path.replace(/:(\w+)/g, '(?<$1>[^/]+)');
  return new RegExp(`^${source}$`);
}

export function resolve(method, pathname) {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname;
  const allowed = [];
  for (const route of ROUTES) {
    const match = route.pattern.exec(path);
    if (!match) continue;
    if (route.method === method) return { handler: route.handler, params: { ...match.groups } };
    allowed.push(route.method);
  }
  if (allowed.length > 0) throw methodNotAllowed(method, path, allowed);
  throw routeNotFound(path);
}

export function createApp({ clock = () => new Date(), store = new TaskStore({ clock }) } = {}) {
  return http.createServer(async (req, res) => {
    const url = new URL(req.url, 'http://localhost');
    try {
      const { handler, params } = resolve(req.method, url.pathname);
      const ctx = { req, url, params, store, clock, readJson: () => readJsonBody(req) };
      const result = await handler(ctx);
      if (result.html !== undefined) sendHtml(res, result.status, result.html);
      else sendJson(res, result.status, result.body, result.headers);
    } catch (err) {
      const error = toHttpError(err);
      sendJson(res, error.status, error.toJSON(), error.headers);
    }
  });
}
