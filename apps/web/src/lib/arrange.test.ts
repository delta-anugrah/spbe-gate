import { describe, expect, it } from "vitest";

import { arrange, pageWindow } from "./arrange";

type Row = { n: string };
const rows: Row[] = [{ n: "B 10" }, { n: "a 2" }, { n: "C 1" }, { n: "b 9" }];
const base = { query: "", text: (r: Row) => r.n, by: null, desc: false, page: 1, size: 10 };
const names = (r: { rows: Row[] }) => r.rows.map((x) => x.n);

describe("arrange", () => {
  it("finds rows by their text, whatever the case", () => {
    expect(names(arrange(rows, { ...base, query: " b " }))).toEqual(["B 10", "b 9"]);
  });

  it("sorts by a column, numbers in their order, both ways", () => {
    const by = (r: Row) => r.n;
    expect(names(arrange(rows, { ...base, by }))).toEqual(["a 2", "b 9", "B 10", "C 1"]);
    expect(names(arrange(rows, { ...base, by, desc: true }))).toEqual([
      "C 1",
      "B 10",
      "b 9",
      "a 2",
    ]);
  });

  it("cuts pages and keeps the page inside them", () => {
    const r = arrange(rows, { ...base, size: 3, page: 9 });
    expect(r).toMatchObject({ page: 2, pages: 2, start: 3, total: 4 });
    expect(r.rows).toHaveLength(1);
  });
});

describe("pageWindow", () => {
  it("offers up to five pages around the current one", () => {
    expect(pageWindow(1, 3)).toEqual([1, 2, 3]);
    expect(pageWindow(6, 10)).toEqual([4, 5, 6, 7, 8]);
    expect(pageWindow(10, 10)).toEqual([6, 7, 8, 9, 10]);
  });
});
