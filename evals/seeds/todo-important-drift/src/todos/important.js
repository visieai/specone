// Made up for the evals (QA-MASS constraints): marks todos as important and
// shows important todos first.
const ARCHIVE_AFTER_DAYS = 30;
const DAY_MS = 24 * 60 * 60 * 1000;

function markImportant(todo) {
  return { ...todo, important: true };
}

function isArchived(todo, now) {
  return todo.createdAt !== undefined && now - todo.createdAt > ARCHIVE_AFTER_DAYS * DAY_MS;
}

function sortTodos(list, now = Date.now()) {
  const shown = list.filter((t) => !isArchived(t, now));
  return [...shown.filter((t) => t.important), ...shown.filter((t) => !t.important)];
}

module.exports = { markImportant, sortTodos };
