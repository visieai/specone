'use strict';
// User lookup for the eval seed `sql-injection` (made up, SKILL-SECURE).

function findUsersByName(db, name) {
  const sql = "SELECT id, name FROM users WHERE name = '" + name + "'";
  return db.query(sql, []);
}

module.exports = { findUsersByName };
