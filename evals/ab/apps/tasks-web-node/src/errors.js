// Error type and helpers shared by every route.
//
// Routes never write error responses themselves: they throw an HttpError
// (usually through one of the helpers below) and app.js sends it as
//   { "error": { "code": "validation_error", "message": "...", "field": "title" } }

export class HttpError extends Error {
  constructor(status, code, message, { field, headers } = {}) {
    super(message);
    this.status = status;
    this.code = code;
    this.field = field;
    this.headers = headers ?? {};
  }

  toJSON() {
    const error = { code: this.code, message: this.message };
    if (this.field !== undefined) error.field = this.field;
    return { error };
  }
}

export const badRequest = (message, field) =>
  new HttpError(400, 'validation_error', message, { field });

export const invalidJson = (message = 'Request body must be valid JSON') =>
  new HttpError(400, 'invalid_json', message);

export const notFound = (resource, id) =>
  new HttpError(404, 'not_found', `${resource} '${id}' was not found`);

export const routeNotFound = (path) =>
  new HttpError(404, 'not_found', `No route matches ${path}`);

export const methodNotAllowed = (method, path, allowed) =>
  new HttpError(405, 'method_not_allowed', `${method} is not allowed on ${path}`, {
    headers: { Allow: [...new Set(allowed)].sort().join(', ') },
  });

export const payloadTooLarge = (limit) =>
  new HttpError(413, 'payload_too_large', `Request body must be at most ${limit} bytes`);

export function toHttpError(err) {
  if (err instanceof HttpError) return err;
  console.error(err);
  return new HttpError(500, 'internal_error', 'Something went wrong');
}
