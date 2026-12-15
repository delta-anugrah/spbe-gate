// Date math of the calendar (components/date-input.tsx). A day is YYYY-MM-DD, counted in UTC so no zone shifts it.

const DAY_MS = 86_400_000;
const ISO_DATE = 10;
const YEAR_MONTH = 7; // YYYY-MM
const WEEK = 7;
const GRID_DAYS = 42; // six weeks: the popover keeps one height every month

const iso = (ms: number): string => new Date(ms).toISOString().slice(0, ISO_DATE);
const ms = (day: string): number => Date.parse(`${day}T00:00:00Z`);

/** Whether `day` is a real YYYY-MM-DD date. */
export function isDay(day: string): boolean {
  return /^\d{4}-\d{2}-\d{2}$/.test(day) && iso(ms(day)) === day;
}

export function addDays(day: string, n: number): string {
  return iso(ms(day) + n * DAY_MS);
}

/** The same day `n` months on, or that month's last day when it is shorter (31 Jan + 1 = 28/29 Feb). */
export function addMonths(day: string, n: number): string {
  const d = new Date(ms(day));
  const first = Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + n, 1);
  const f = new Date(first);
  const last = new Date(Date.UTC(f.getUTCFullYear(), f.getUTCMonth() + 1, 0)).getUTCDate();
  return iso(first + (Math.min(d.getUTCDate(), last) - 1) * DAY_MS);
}

/** The first day of `day`'s month. */
export function monthOf(day: string): string {
  return `${day.slice(0, YEAR_MONTH)}-01`;
}

/** The six weeks shown for `day`'s month, Monday first, with the days of the months around it. */
export function monthGrid(day: string): string[] {
  const first = ms(monthOf(day));
  const back = (new Date(first).getUTCDay() + WEEK - 1) % WEEK; // days since Monday
  return Array.from({ length: GRID_DAYS }, (_, i) => iso(first + (i - back) * DAY_MS));
}

/** Monday (start) or Sunday (end) of `day`'s week. */
export function weekEdge(day: string, edge: "start" | "end"): string {
  const back = (new Date(ms(day)).getUTCDay() + WEEK - 1) % WEEK;
  return addDays(day, edge === "start" ? -back : WEEK - 1 - back);
}

/** Whether `day` lies inside min..max (either may be empty). */
export function inRange(day: string, min?: string, max?: string): boolean {
  return (!min || day >= min) && (!max || day <= max);
}

/** `day` moved into min..max. */
export function clampDay(day: string, min?: string, max?: string): string {
  if (min && day < min) return min;
  if (max && day > max) return max;
  return day;
}
