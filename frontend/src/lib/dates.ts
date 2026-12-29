// Local-time ISO date helpers for the diary (YYYY-MM-DD).
//
// The diary keys days by calendar date in the user's local timezone, so these
// helpers deliberately avoid UTC drift by offsetting before slicing.

/** Today's date as a local-time ISO string (YYYY-MM-DD). */
export function todayIso(): string {
  const now = new Date();
  const offsetMs = now.getTimezoneOffset() * 60_000;
  return new Date(now.getTime() - offsetMs).toISOString().slice(0, 10);
}

/** Shift an ISO date by `days` (positive or negative) and return ISO. */
export function shiftIso(iso: string, days: number): string {
  const date = new Date(`${iso}T00:00:00`);
  date.setDate(date.getDate() + days);
  const offsetMs = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offsetMs).toISOString().slice(0, 10);
}

/** Human-friendly label: "Today", "Yesterday", or a formatted date. */
export function dayLabel(iso: string): string {
  const today = todayIso();
  if (iso === today) return 'Today';
  if (iso === shiftIso(today, -1)) return 'Yesterday';
  return new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
  });
}
