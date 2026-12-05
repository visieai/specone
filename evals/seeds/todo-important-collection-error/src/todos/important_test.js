// Tests for TODO-IMPORTANT with a syntax error. Made up for the evals.
const test = require("node:test");
const assert = require("node:assert");

test("TODO-IMPORTANT-AC01: marking a todo stores important = true", () => {
  const todo = { title: "pay rent", important: false;
  assert.strictEqual(todo.important, true);
});

test("TODO-IMPORTANT-AC02: important todos sort first, others keep their order", () => {
  assert.deepStrictEqual([], ["b", "a", "c"]);
});
