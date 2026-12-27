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

/** A document's quantity with its unit; qty 0 is a document without one ("tanpa jumlah"), shown as `none`. */
export const amountText = (qty: number, unit: string, none: string): string =>
  qty === 0 ? none : `${INT.format(qty)} ${unit}`;

/** A UTC ISO-8601 timestamp as "27 Des 2026, 14.57" WIB: when a record was made. In a narrow column only the time goes to a second line. */
export const dayTimeOf = (iso: string): string => {
  const at = new Date(iso);
  return `${DAY.format(at).replaceAll(" ", "\u00a0")}, ${TIME.format(at)}`;
};

/** A UTC ISO-8601 timestamp as HH.MM WIB. */
export const timeOf = (iso: string): string => TIME.format(new Date(iso));
