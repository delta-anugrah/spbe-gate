import type { Clock } from "@spbe-gate/core";

import { localDate, localTime } from "./days";

/** The browser's wall clock, the Clock of packages/core for client components (core itself is server-only). */
export const browserClock: Clock = {
  // eslint-disable-next-line no-restricted-syntax -- the one place the browser reads the wall clock (DATA-5)
  now: () => new Date(),
};

/** Today in WIB as YYYY-MM-DD. */
export function todayWib(clock: Clock = browserClock): string {
  return localDate(clock.now(), "Asia/Jakarta");
}

/** Now to the minute in the tablet's own zone, as a datetime-local field holds it (YYYY-MM-DDTHH:MM). */
export function localMinute(clock: Clock = browserClock): string {
  const now = clock.now();
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  return `${localDate(now, zone)}T${localTime(now, zone)}`;
}
