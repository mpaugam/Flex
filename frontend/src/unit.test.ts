// Unit tests of the pure helpers (formatting, geometry, calendar link). Components are
// covered by the end-to-end tests in e2e/.
import { describe, expect, it } from "vitest";

import { firstOccurrence, googleCalendarUrl } from "./calendar";
import { cmToLength, formatDelta, kgToUnit, lengthToCm, parseDay, toDayString } from "./format";
import { apply, compose, IDENTITY, invert, isIdentity, manual, NO_ADJUST, type Matrix } from "./geometry";
import type { ReminderStatus } from "./types";

describe("format", () => {
  it("parses and prints days without time zone shifts", () => {
    const day = parseDay("2026-03-29"); // a daylight saving change in Europe
    expect(day.getDate()).toBe(29);
    expect(toDayString(day)).toBe("2026-03-29");
  });

  it("converts units both ways", () => {
    expect(kgToUnit(100, "kg")).toBe(100);
    expect(kgToUnit(100, "lb")).toBeCloseTo(220.46, 1);
    expect(lengthToCm(cmToLength(80, "lb"), "lb")).toBeCloseTo(80, 6);
  });

  it("signs deltas with a real minus", () => {
    expect(formatDelta(-1.25, " kg")).toContain("−");
    expect(formatDelta(2, " kg")).toContain("+");
  });
});

describe("geometry", () => {
  const m: Matrix = [1.1, 0.2, -0.2, 1.1, 0.05, -0.03];

  it("inverts and composes", () => {
    const back = compose(invert(m), m);
    back.forEach((v, i) => expect(v).toBeCloseTo(IDENTITY[i], 9));
    const [x, y] = apply(invert(m), apply(m, [0.3, 0.7]));
    expect(x).toBeCloseTo(0.3, 9);
    expect(y).toBeCloseTo(0.7, 9);
  });

  it("treats no adjustment as the identity", () => {
    expect(isIdentity(NO_ADJUST)).toBe(true);
    manual(NO_ADJUST, 0.6).forEach((v, i) => expect(v).toBeCloseTo(IDENTITY[i], 9));
    expect(isIdentity({ ...NO_ADJUST, rot: 1 })).toBe(false);
  });
});

describe("calendar", () => {
  const status = (patch: Partial<ReminderStatus>): ReminderStatus => ({
    interval: "monthly",
    due: false,
    last_entry_on: "2026-05-01",
    next_due_on: "2026-06-01",
    usual_hour: 7,
    ...patch,
  });
  const today = new Date(2026, 4, 10, 12);

  it("starts on the next due day at the usual hour", () => {
    const start = firstOccurrence(status({}), today);
    expect([start.getMonth(), start.getDate(), start.getHours()]).toEqual([5, 1, 7]);
  });

  it("starts today when overdue, at 10:00 without a habit", () => {
    const start = firstOccurrence(status({ next_due_on: "2026-04-01", usual_hour: null }), today);
    expect([start.getMonth(), start.getDate(), start.getHours()]).toEqual([4, 10, 10]);
  });

  it("builds a recurring Google Calendar link, none when reminders are off", () => {
    const url = new URL(googleCalendarUrl(status({ interval: "biweekly" }), "https://flex.example.org", today)!);
    expect(url.hostname).toBe("calendar.google.com");
    expect(url.searchParams.get("recur")).toBe("RRULE:FREQ=WEEKLY;INTERVAL=2");
    expect(url.searchParams.get("dates")).toBe("20260601T070000/20260601T073000");
    expect(url.searchParams.get("details")).toContain("https://flex.example.org");
    expect(googleCalendarUrl(status({ interval: "off" }), "x", today)).toBeNull();
  });
});
