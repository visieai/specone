'use strict';
// In-memory stand-in for a database client: records every query, no dependency.

class FakeClient {
  constructor(rows) {
    this.rows = rows || [];
    this.calls = [];
  }

  query(sql, params) {
    this.calls.push({ sql, params });
    return this.rows;
  }
}

module.exports = { FakeClient };
