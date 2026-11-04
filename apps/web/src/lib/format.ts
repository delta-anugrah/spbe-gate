// Data is UTC; the gate keeper reads WIB (Asia/Jakarta).
const WIB = "Asia/Jakarta";

export const TIME = new Intl.DateTimeFormat("id-ID", {
  timeZone: WIB,
  hour: "2-digit",
  minute: "2-digit",
});
export const SECONDS = new Intl.DateTimeFormat("id-ID", {
  timeZone: WIB,
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
});
export const DAY = new Intl.DateTimeFormat("id-ID", {
  timeZone: WIB,
  day: "numeric",
  month: "short",
  year: "numeric",
});
export const WEEKDAY = new Intl.DateTimeFormat("id-ID", { timeZone: WIB, weekday: "short" });
export const NUM = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 2 });
export const INT = new Intl.NumberFormat("id-ID");

/** A UTC ISO-8601 timestamp as HH.MM WIB. */
export const timeOf = (iso: string): string => TIME.format(new Date(iso));
