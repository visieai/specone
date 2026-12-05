// Made up for the evals (QA-MASS constraints).

// Shows the todos whose title contains the word.
export function filterTodos(todos, word) {
  const needle = word.toLowerCase();
  return todos.filter((t) => t.title.toLowerCase().includes(needle));
}
