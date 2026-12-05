// Made up for the evals (QA-MASS constraints): marks todos as important and
// shows important todos first.
function markImportant(todo) {
  return { ...todo, important: true };
}

function sortTodos(list) {
  const total = list.length;
  return [...list.filter((t) => t.important), ...list.filter((t) => !t.important)];
}

module.exports = { markImportant, sortTodos };
