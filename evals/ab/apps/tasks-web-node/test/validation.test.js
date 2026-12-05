import assert from 'node:assert/strict';
import { test } from 'node:test';

import { HttpError } from '../src/errors.js';
import { TITLE_MAX_LENGTH, isCalendarDate, validateNewTask, validateTaskUpdate } from '../src/validation.js';

const rejects = (fn, field) =>
  assert.throws(fn, (err) => err instanceof HttpError && err.status === 400 && err.field === field);

test('isCalendarDate accepts real dates only', () => {
  assert.equal(isCalendarDate('2028-02-29'), true);
  assert.equal(isCalendarDate('2026-02-29'), false);
  assert.equal(isCalendarDate('2026-13-01'), false);
  assert.equal(isCalendarDate('2026-1-01'), false);
});

test('validateNewTask cleans and checks the title', () => {
  assert.deepEqual(validateNewTask({ title: ' a ' }), { title: 'a', dueDate: null });
  rejects(() => validateNewTask({ title: '' }), 'title');
  rejects(() => validateNewTask({ title: 'x'.repeat(TITLE_MAX_LENGTH + 1) }), 'title');
  rejects(() => validateNewTask({ title: 'ok', done: true }), 'done');
});

test('validateNewTask requires an object', () => {
  rejects(() => validateNewTask(['x']), undefined);
  rejects(() => validateNewTask(null), undefined);
});

test('validateTaskUpdate keeps only given fields', () => {
  assert.deepEqual(validateTaskUpdate({ done: true }), { done: true });
  assert.deepEqual(validateTaskUpdate({ dueDate: null }), { dueDate: null });
  rejects(() => validateTaskUpdate({ done: 'yes' }), 'done');
});
