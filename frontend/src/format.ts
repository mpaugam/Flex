import { LOCALE } from "./strings";
import type { WeightUnit } from "./types";

const LB_PER_KG = 2.20462262185;

/** "2024-02-11" -> Date at local midnight (never shifted by the timezone). */
export function parseDay(day: string): Date {
  const [y, m, d] = day.split("-").map(Number);
  return new Date(y, m - 1, d);
}

export function toDayString(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

const longDate = new Intl.DateTimeFormat(LOCALE, {
  day: "numeric",
  month: "long",
  year: "numeric",
});
const monthShort = new Intl.DateTimeFormat(LOCALE, { month: "short" });

export const formatDay = (day: string) => longDate.format(parseDay(day));
export const formatMonth = (date: Date) => monthShort.format(date);

export function kgToUnit(kg: number, unit: WeightUnit): number {
  return unit === "lb" ? kg * LB_PER_KG : kg;
}

export function formatWeight(kg: number, unit: WeightUnit): string {
  return `${kgToUnit(kg, unit).toFixed(1)} ${unit}`;
}

export function formatDelta(value: number, suffix: string, digits = 1): string {
  const rounded = Number(value.toFixed(digits));
  if (rounded === 0) return `±0 ${suffix}`;
  return `${rounded > 0 ? "+" : "−"}${Math.abs(rounded).toFixed(digits)} ${suffix}`;
}
