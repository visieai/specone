// Validation of request bodies. Every function returns cleaned data or throws
// badRequest() naming the offending field, so routes only see clean input.
import { badRequest } from './errors.js';

export const TITLE_MAX_LENGTH = 120;
export const PRIORITIES = ['low', 'normal', 'high'];
const DATE_PATTERN = /^(\d{4})-(\d{2})-(\d{2})$/;

const NEW_TASK_FIELDS = new Set(['title', 'dueDate', 'priority']);
const UPDATE_FIELDS = new Set(['title', 'done', 'dueDate', 'priority']);

export function requireObject(body) {
  if (body === null || typeof body !== 'object' || Array.isArray(body)) {
    throw badRequest('Request body must be a JSON object');
  }
  return body;
}

export function rejectUnknownFields(body, allowed) {
  const unknown = Object.keys(body).filter((key) => !allowed.has(key)).sort();
  if (unknown.length > 0) throw badRequest(`Unknown field '${unknown[0]}'`, unknown[0]);
}

export function cleanTitle(value) {
  if (typeof value !== 'string') throw badRequest('title must be a string', 'title');
  const title = value.trim();
  if (title === '') throw badRequest('title must not be empty', 'title');
  if (title.length > TITLE_MAX_LENGTH) {
    throw badRequest(`title must be at most ${TITLE_MAX_LENGTH} characters`, 'title');
  }
  return title;
}

export function cleanDone(value) {
  if (typeof value !== 'boolean') throw badRequest('done must be true or false', 'done');
  return value;
}

export function cleanPriority(value) {
  if (!PRIORITIES.includes(value)) {
    throw badRequest(`priority must be one of ${PRIORITIES.join(', ')}`, 'priority');
  }
  return value;
}

// A calendar date as "YYYY-MM-DD" (no time, no time zone), or null.
export function isCalendarDate(text) {
  const match = DATE_PATTERN.exec(text);
  if (!match) return false;
  const [year, month, day] = match.slice(1).map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  return (
    date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day
  );
}

export function cleanDueDate(value) {
  if (value === null || value === undefined) return null;
  if (typeof value !== 'string' || !isCalendarDate(value)) {
    throw badRequest('dueDate must be a date like 2026-04-30, or null', 'dueDate');
  }
  return value;
}

export function validateNewTask(body) {
  requireObject(body);
  rejectUnknownFields(body, NEW_TASK_FIELDS);
  if (!('title' in body)) throw badRequest('title is required', 'title');
  const task = { title: cleanTitle(body.title), dueDate: cleanDueDate(body.dueDate) };
  if ('priority' in body) task.priority = cleanPriority(body.priority);
  return task;
}

export function validateTaskUpdate(body) {
  requireObject(body);
  rejectUnknownFields(body, UPDATE_FIELDS);
  const changes = {};
  if ('title' in body) changes.title = cleanTitle(body.title);
  if ('done' in body) changes.done = cleanDone(body.done);
  if ('dueDate' in body) changes.dueDate = cleanDueDate(body.dueDate);
  if ('priority' in body) changes.priority = cleanPriority(body.priority);
  if (Object.keys(changes).length === 0) throw badRequest('Nothing to update');
  return changes;
}
