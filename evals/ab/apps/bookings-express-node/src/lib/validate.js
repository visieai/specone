// Input checks. Each helper returns the clean value or throws a 400
//   { "error": { "code": "validation_error", "message": "...", "field": "<name>" } }
import { HttpError } from './errors.js';

export const invalid = (field, message) => new HttpError(400, 'validation_error', message, field);

export function requireString(body, field, { max = 100 } = {}) {
  const value = body?.[field];
  if (typeof value !== 'string' || !value.trim()) throw invalid(field, `${field} is required`);
  if (value.trim().length > max) throw invalid(field, `${field} must be at most ${max} characters`);
  return value.trim();
}

export function requireInt(body, field, { min = 1, max = Number.MAX_SAFE_INTEGER } = {}) {
  const value = body?.[field];
  if (!Number.isInteger(value) || value < min || value > max) {
    throw invalid(field, `${field} must be a whole number from ${min} to ${max}`);
  }
  return value;
}

export function requireDate(body, field) {
  const value = body?.[field];
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value) || Number.isNaN(Date.parse(value))) {
    throw invalid(field, `${field} must be a date like 2026-05-01`);
  }
  return value;
}
