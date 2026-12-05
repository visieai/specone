// Made up for the evals (QA-MASS constraints).
import { listTodos } from "../todos/list.js";

export function getTodos(req, res) {
  res.json(listTodos(req.user.id));
}
