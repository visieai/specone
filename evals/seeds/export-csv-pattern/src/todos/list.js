// Made up for the evals (QA-MASS constraints).
const store = new Map();

export function listTodos(ownerId) {
  return store.get(ownerId) ?? [];
}
