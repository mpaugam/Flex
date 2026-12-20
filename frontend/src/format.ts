import { LOCALE } from "./strings";
import type { Measurement, WeightUnit } from "./types";
import { isSkinfold } from "./types";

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

const weekday = new Intl.DateTimeFormat(LOCALE, { weekday: "long" });
export const formatWeekday = (day: string) => weekday.format(parseDay(day));

/** Whole days from one day string to another (calendar days, DST safe). */
export function daysBetween(from: string, to: string): number {
  const utc = (day: string) => {
    const [y, m, d] = day.split("-").map(Number);
    return Date.UTC(y, m - 1, d);
  };
  return Math.round((utc(to) - utc(from)) / 86_400_000);
}

export function kgToUnit(kg: number, unit: WeightUnit): number {
  return unit === "lb" ? kg * LB_PER_KG : kg;
}

const CM_PER_IN = 2.54;

/** Body measurements follow the weight unit: centimetres with kg, inches with lb. */
export const lengthUnit = (unit: WeightUnit) => (unit === "lb" ? "in" : "cm");
export const cmToLength = (cm: number, unit: WeightUnit) => (unit === "lb" ? cm / CM_PER_IN : cm);
/** A measurement as shown: tape in the user's length unit, skinfolds always in mm. */
export const measureUnit = (m: Measurement, unit: WeightUnit) => (isSkinfold(m) ? "mm" : lengthUnit(unit));
export const measureToDisplay = (m: Measurement, value: number, unit: WeightUnit) =>
  isSkinfold(m) ? value : cmToLength(value, unit);
export const measureFromDisplay = (m: Measurement, value: number, unit: WeightUnit) =>
  isSkinfold(m) ? value : lengthToCm(value, unit);
export const lengthToCm = (value: number, unit: WeightUnit) => (unit === "lb" ? value * CM_PER_IN : value);

export function formatWeight(kg: number, unit: WeightUnit): string {
  return `${kgToUnit(kg, unit).toFixed(1)} ${unit}`;
}

export function formatDelta(value: number, suffix: string, digits = 1): string {
  const rounded = Number(value.toFixed(digits));
  if (rounded === 0) return `±0 ${suffix}`;
  return `${rounded > 0 ? "+" : "−"}${Math.abs(rounded).toFixed(digits)} ${suffix}`;
}
