// Tests for TODO-IMPORTANT. Made up for the evals (QA-MASS constraints).
const test = require("node:test");
const assert = require("node:assert");

// Loads the code under test inside the test, so a missing module is an
// assertion failure, not a load error.
function load() {
  try {
    return require("./important.js");
  } catch {
    assert.fail("src/todos/important.js missing");
  }
}

test("TODO-IMPORTANT-AC01: marking a todo stores important = true", () => {
  const { markImportant } = load();
  const todo = { title: "pay rent", important: false };
  assert.strictEqual(markImportant(todo).important, true);
});

test("TODO-IMPORTANT-AC02: important todos sort first, others keep their order", () => {
  const { sortTodos } = load();
  const list = [{ title: "a" }, { title: "b", important: true }, { title: "c" }];
  assert.deepStrictEqual(
    sortTodos(list).map((t) => t.title),
    ["b", "a", "c"],
  );
});
