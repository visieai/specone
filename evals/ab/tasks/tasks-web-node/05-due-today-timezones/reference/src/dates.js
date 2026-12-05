// Calendar-date helpers. Due dates are plain "YYYY-MM-DD" strings; "today"
// depends on the caller's time zone, so it is computed from the injected
// clock and an IANA zone name.

export function isTimeZone(name) {
  if (typeof name !== 'string' || name.trim() === '') return false;
  try {
    new Intl.DateTimeFormat('en-US', { timeZone: name });
    return true;
  } catch {
    return false;
  }
}

// The calendar date ("YYYY-MM-DD") of `instant` in `timeZone`.
export function calendarDateIn(instant, timeZone) {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(instant);
  const get = (type) => parts.find((part) => part.type === type).value;
  return `${get('year')}-${get('month')}-${get('day')}`;
}
