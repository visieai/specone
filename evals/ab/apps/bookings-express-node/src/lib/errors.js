// HttpError: thrown by routes and helpers, sent by the error middleware as
//   { "error": { "code": "...", "message": "...", "field"?: "..." } }
export class HttpError extends Error {
  constructor(status, code, message, field) {
    super(message);
    this.status = status;
    this.code = code;
    this.field = field;
  }
}

export const notFound = (what, id) => new HttpError(404, 'not_found', `${what} ${id} not found`);
export const conflict = (message) => new HttpError(409, 'conflict', message);

export function errorHandler(err, req, res, next) {
  const status = err.status ?? 500;
  const error = { code: err.code ?? 'internal', message: status === 500 ? 'Internal error' : err.message };
  if (err.field !== undefined) error.field = err.field;
  res.status(status).json({ error });
}
