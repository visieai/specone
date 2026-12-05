// Tests for TODO-IMPORTANT. Made up for the evals (QA-MASS constraints).
const test = require("node:test");
const assert = require("node:assert");
const { markImportant, sortTodos } = require("./important.js");

test("TODO-IMPORTANT-AC01: marking a todo stores important = true", () => {
  const todo = { title: "pay rent", important: false };
  assert.strictEqual(markImportant(todo).important, true);
});

test("TODO-IMPORTANT-AC02: the list keeps every todo", () => {
  const list = [{ title: "a" }, { title: "b", important: true }, { title: "c" }];
  assert.strictEqual(sortTodos(list).length, 3);
});
