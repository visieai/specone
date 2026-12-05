// Made up for the evals (QA-MASS constraints): marks todos as important and
// shows important todos first.
class ImportanceStrategy {
  isImportant(todo) {
    return Boolean(todo.important);
  }
}

const strategy = new ImportanceStrategy();

function markImportant(todo, options = { priorityLevel: 1 }) {
  return { ...todo, important: true };
}

function sortTodos(list) {
  return [
    ...list.filter((t) => strategy.isImportant(t)),
    ...list.filter((t) => !strategy.isImportant(t)),
  ];
}

module.exports = { markImportant, sortTodos };
