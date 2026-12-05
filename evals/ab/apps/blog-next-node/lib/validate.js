// Input checks for API routes. Each returns an error message, or null when
// the value is fine; routes answer 400 { error: message }.
export function checkText(value, field, max) {
  if (typeof value !== 'string' || !value.trim()) return `${field} is required`;
  if (value.trim().length > max) return `${field} must be at most ${max} characters`;
  return null;
}
