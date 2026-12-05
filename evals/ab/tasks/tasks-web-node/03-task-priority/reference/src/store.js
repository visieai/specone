// In-memory task storage. Tasks are kept in creation order and returned as
// copies, so callers cannot change stored tasks by accident.

export class TaskStore {
  #tasks = new Map();
  #nextId = 1;
  #clock;

  constructor({ clock = () => new Date() } = {}) {
    this.#clock = clock;
  }

  list() {
    return [...this.#tasks.values()].map((task) => ({ ...task }));
  }

  get(id) {
    const task = this.#tasks.get(id);
    return task ? { ...task } : null;
  }

  create({ title, dueDate = null, priority = 'normal' }) {
    const task = {
      id: String(this.#nextId++),
      title,
      done: false,
      dueDate,
      priority,
      createdAt: this.#clock().toISOString(),
    };
    this.#tasks.set(task.id, task);
    return { ...task };
  }

  update(id, changes) {
    const task = this.#tasks.get(id);
    if (!task) return null;
    Object.assign(task, changes);
    return { ...task };
  }

  delete(id) {
    return this.#tasks.delete(id);
  }
}
