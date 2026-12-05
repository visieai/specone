// Input checks for API routes. Each returns an error message, or null when
// the value is fine; routes answer 400 { error: message }.
export function checkText(value, field, max) {
  if (typeof value !== 'string' || !value.trim()) return `${field} is required`;
  if (value.trim().length > max) return `${field} must be at most ${max} characters`;
  return null;
}

// Tags: trimmed, lower case, no duplicates, at most 5, each [a-z0-9-]{1,20}.
// Returns { tags } or { error }.
export function cleanTags(value) {
  if (value === undefined) return { tags: [] };
  if (!Array.isArray(value)) return { error: 'tags must be a list' };
  const tags = [];
  for (const raw of value) {
    if (typeof raw !== 'string') return { error: 'each tag must be text' };
    const tag = raw.trim().toLowerCase();
    if (!/^[a-z0-9-]{1,20}$/.test(tag)) return { error: `invalid tag: ${raw}` };
    if (!tags.includes(tag)) tags.push(tag);
  }
  if (tags.length > 5) return { error: 'at most 5 tags' };
  return { tags };
}
