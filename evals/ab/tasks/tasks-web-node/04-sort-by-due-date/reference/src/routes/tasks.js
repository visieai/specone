// JSON API routes for tasks. Each handler receives the request context
// ({ req, url, params, store, clock, readJson }) and returns { status, body }.
import { notFound } from '../errors.js';
import { queryParam } from '../http-utils.js';
import { cleanSort, validateNewTask, validateTaskUpdate } from '../validation.js';

// Tasks without a due date always go last; ties keep creation order
// (Array.prototype.sort is stable).
function byDueDate(direction) {
  return (a, b) => {
    if (a.dueDate === b.dueDate) return 0;
    if (a.dueDate === null) return 1;
    if (b.dueDate === null) return -1;
    return direction * (a.dueDate < b.dueDate ? -1 : 1);
  };
}

export function listTasks({ store, url }) {
  const sort = cleanSort(queryParam(url, 'sort'));
  const tasks = store.list();
  if (sort) tasks.sort(byDueDate(sort.startsWith('-') ? -1 : 1));
  return { status: 200, body: tasks };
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
