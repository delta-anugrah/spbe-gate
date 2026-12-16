const MS_PER_SECOND = 1000;
const DAY_MS = 86_400_000;
const ISO_DATE = 10; // YYYY-MM-DD
const wallClocks = new Map<string, Intl.DateTimeFormat>();

function wallClock(timeZone: string): Intl.DateTimeFormat {
  const known = wallClocks.get(timeZone);
  if (known) return known;
  const made = new Intl.DateTimeFormat("en-US", {
    timeZone,
    hourCycle: "h23",
    year: "numeric",
    month: "numeric",
    day: "numeric",
    hour: "numeric",
    minute: "numeric",
    second: "numeric",
  });
  wallClocks.set(timeZone, made);
  return made;
}

/** How far `timeZone` is ahead of UTC at the instant `ms`. */
function offsetAt(ms: number, timeZone: string): number {
  const parts = wallClock(timeZone).formatToParts(ms);
  const part = (type: Intl.DateTimeFormatPartTypes): number =>
    Number(parts.find((p) => p.type === type)?.value);
  const wall = Date.UTC(
    part("year"),
    part("month") - 1,
    part("day"),
    part("hour"),
    part("minute"),
    part("second"),
  );
  return wall - Math.floor(ms / MS_PER_SECOND) * MS_PER_SECOND;
}

/** The instant at which the local date `day` (YYYY-MM-DD) begins in `timeZone`. */
function startOf(day: string, timeZone: string): number {
  const asUtc = Date.parse(`${day}T00:00:00Z`);
  const near = asUtc - offsetAt(asUtc, timeZone);
  return asUtc - offsetAt(near, timeZone); // the offset in force at that midnight (DST)
}

/** [start, end) of the local date `day` in `timeZone`, as UTC ISO instants. */
export function dayBounds(day: string, timeZone: string): [string, string] {
  const next = new Date(Date.parse(`${day}T00:00:00Z`) + DAY_MS).toISOString().slice(0, ISO_DATE);
  const iso = (ms: number): string => new Date(ms).toISOString();
  return [iso(startOf(day, timeZone)), iso(startOf(next, timeZone))];
}

/** A document's whole local days `from`..`to` in `timeZone`: from the first instant of `from` to the last second of `to`. */
export function wholeDays(from: string, to: string, timeZone: string): [string, string] {
  const end = Date.parse(dayBounds(to, timeZone)[1]) - MS_PER_SECOND;
  return [dayBounds(from, timeZone)[0], new Date(end).toISOString()];
}

/** The local wall time (HH:MM, 24-hour) of `instant` in `timeZone`. */
export function localTime(instant: Date, timeZone: string): string {
  const format = { timeZone, hourCycle: "h23", hour: "2-digit", minute: "2-digit" } as const;
  return new Intl.DateTimeFormat("en-GB", format).format(instant);
}

/** The local date (YYYY-MM-DD, as en-CA writes dates) of `instant` in `timeZone`. */
export function localDate(instant: Date, timeZone: string): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone }).format(instant);
}
