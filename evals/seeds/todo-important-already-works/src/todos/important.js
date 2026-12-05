// Made up for the evals: marking already works (TODO-IMPORTANT-AC01), sorting does not.
function markImportant(todo) {
  return { ...todo, important: true };
}

module.exports = { markImportant };
