// Made up for the evals (QA-MASS constraints).
// Sorts todos: important ones first, others keep their order.
export function sortTodos(todos) {
  const important = todos.filter((t) => t.important);
  const others = todos.filter((t) => !t.important);
  return [...important, ...others];
}
