// JSON API routes for tasks. Each handler receives the request context
// ({ req, url, params, store, clock, readJson }) and returns { status, body }.
import { notFound } from '../errors.js';
import { queryParam } from '../http-utils.js';
import { cleanDoneFilter, validateNewTask, validateTaskUpdate } from '../validation.js';

export function listTasks({ store, url }) {
  const done = cleanDoneFilter(queryParam(url, 'done'));
  const tasks = store.list();
  return { status: 200, body: done === undefined ? tasks : tasks.filter((t) => t.done === done) };
}

export function getTask({ store, params }) {
  const task = store.get(params.id);
  if (!task) throw notFound('Task', params.id);
  return { status: 200, body: task };
}

export async function createTask({ store, readJson }) {
  const data = validateNewTask(await readJson());
  return { status: 201, body: store.create(data) };
}

export async function updateTask({ store, params, readJson }) {
  const changes = validateTaskUpdate(await readJson());
  const task = store.update(params.id, changes);
  if (!task) throw notFound('Task', params.id);
  return { status: 200, body: task };
}

export function deleteTask({ store, params }) {
  if (!store.delete(params.id)) throw notFound('Task', params.id);
  return { status: 204 };
}
