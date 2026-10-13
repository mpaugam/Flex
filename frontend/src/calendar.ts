// The photo reminder as a recurring calendar event. Google Calendar takes it as a link the
// user opens (nothing is sent by Flex); other calendar apps import the .ics file.
import type { ReminderInterval, ReminderStatus } from "./types";

const RRULES: Record<Exclude<ReminderInterval, "off">, string> = {
  weekly: "FREQ=WEEKLY",
  biweekly: "FREQ=WEEKLY;INTERVAL=2",
  monthly: "FREQ=MONTHLY",
};

const pad = (n: number) => String(n).padStart(2, "0");
const stamp = (d: Date) =>
  `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}T${pad(d.getHours())}${pad(d.getMinutes())}00`;

/** First occurrence: the next due day (today if overdue), at the usual photo hour or 10:00. */
export function firstOccurrence(status: ReminderStatus, today = new Date()): Date {
  const due = status.next_due_on ? new Date(`${status.next_due_on}T00:00:00`) : today;
  const day = due < today ? today : due;
  return new Date(day.getFullYear(), day.getMonth(), day.getDate(), status.usual_hour ?? 10);
}

export function googleCalendarUrl(status: ReminderStatus, appUrl: string, today = new Date()) {
  if (status.interval === "off") return null;
  const start = firstOccurrence(status, today);
  const end = new Date(start.getTime() + 30 * 60_000);
  const params = new URLSearchParams({
    action: "TEMPLATE",
    text: "Progress photos (Flex)",
    dates: `${stamp(start)}/${stamp(end)}`,
    details: `Same place, same light, same camera height as last time.\n${appUrl}`,
    recur: `RRULE:${RRULES[status.interval]}`,
    ctz: Intl.DateTimeFormat().resolvedOptions().timeZone,
  });
  return `https://calendar.google.com/calendar/render?${params}`;
}
