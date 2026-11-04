import type { Clock } from "@spbe-gate/core";

/** The browser's wall clock, the Clock of packages/core for client components (core itself is server-only). */
export const browserClock: Clock = {
  // eslint-disable-next-line no-restricted-syntax -- the one place the browser reads the wall clock (DATA-5)
  now: () => new Date(),
};

const WIB_DATE = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Jakarta" });

/** Today in WIB as YYYY-MM-DD (en-CA formats dates that way). */
export function todayWib(clock: Clock = browserClock): string {
  return WIB_DATE.format(clock.now());
}
