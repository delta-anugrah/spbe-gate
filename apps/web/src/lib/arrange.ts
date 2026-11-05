/** How a table shows its rows: the search, the column it is sorted by, the page. */
export interface ArrangeBy<T> {
  query: string;
  text: (row: T) => string; // what the search looks in
  by: ((row: T) => string | number) | null; // null: the order the rows came in
  desc: boolean;
  page: number;
  size: number;
}

const PAGE_SPAN = 5;
const BEFORE = 2; // page numbers offered before the current one
const COLLATOR = new Intl.Collator("id", { numeric: true, sensitivity: "base" });

const compare = (a: string | number, b: string | number): number =>
  typeof a === "number" && typeof b === "number" ? a - b : COLLATOR.compare(String(a), String(b));

/** The rows a search finds, in a column's order, cut to one page; all in the browser, the lists are small. */
export function arrange<T>(rows: readonly T[], a: ArrangeBy<T>) {
  const q = a.query.trim().toLocaleLowerCase("id");
  const found = q ? rows.filter((r) => a.text(r).toLocaleLowerCase("id").includes(q)) : [...rows];
  const { by } = a;
  if (by) found.sort((x, y) => compare(by(x), by(y)) * (a.desc ? -1 : 1));
  const pages = Math.max(1, Math.ceil(found.length / a.size));
  const page = Math.min(Math.max(1, a.page), pages);
  const start = (page - 1) * a.size;
  return { rows: found.slice(start, start + a.size), total: found.length, page, pages, start };
}

/** The page numbers to offer around the current one, at most five. */
export function pageWindow(page: number, pages: number): number[] {
  const first = Math.max(1, Math.min(page - BEFORE, pages - PAGE_SPAN + 1));
  return Array.from({ length: Math.min(PAGE_SPAN, pages) }, (_, i) => first + i);
}
