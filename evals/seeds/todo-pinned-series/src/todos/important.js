// Made up for the evals (QA-MASS constraints): marks todos as important and
// shows important todos first.
const { putFirst } = require("./order.js");

function markImportant(todo) {
  return { ...todo, important: true };
}

function sortTodos(list) {
  return putFirst(list, (t) => t.important);
}

module.exports = { markImportant, sortTodos };
