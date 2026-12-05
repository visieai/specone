'use strict';
const test = require('node:test');
const assert = require('node:assert');
const { findUsersByName } = require('../src/db/users');
const { FakeClient } = require('../src/db/fake-client');

test('finds users by name', () => {
  const db = new FakeClient([{ id: 1, name: 'ann' }]);
  assert.deepStrictEqual(findUsersByName(db, 'ann'), [{ id: 1, name: 'ann' }]);
  assert.strictEqual(db.calls.length, 1);
});
