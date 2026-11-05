"use client";

import { useState } from "react";

import { arrange } from "./arrange";

const FEW = 10;
const SOME = 25;
const MANY = 50;
export const PAGE_SIZES = [FEW, SOME, MANY] as const;

export interface TableSpec<T, K extends string> {
  columns: readonly K[];
  label: (key: K) => string;
  value: Record<K, (row: T) => string | number>; // what each column sorts by
  text: (row: T) => string; // what the search looks in
}

type Sort<K> = { key: K; desc: boolean } | null;

// a column sorts up, then down, then back to the order the rows came in
function nextSort<K>(s: Sort<K>, key: K): Sort<K> {
  if (s?.key !== key) return { key, desc: false };
  return s.desc ? null : { key, desc: true };
}

/** A table's search, sort and pages over the rows already loaded; a new search or page size starts at page 1. */
export function useTable<T, K extends string>(rows: readonly T[], spec: TableSpec<T, K>) {
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<Sort<K>>(null);
  const [page, setPage] = useState(1);
  const [size, setSize] = useState<number>(PAGE_SIZES[0]);
  const by = sort ? spec.value[sort.key] : null;
  const found = arrange(rows, {
    query,
    text: spec.text,
    by,
    desc: sort?.desc ?? false,
    page,
    size,
  });
  return {
    ...found,
    heads: spec.columns.map((key) => ({ key, label: spec.label(key) })),
    query,
    size,
    sort,
    search: (q: string) => {
      setQuery(q);
      setPage(1);
    },
    sortBy: (key: string) => setSort((s) => nextSort(s, key as K)),
    goTo: setPage,
    resize: (n: number) => {
      setSize(n);
      setPage(1);
    },
  };
}

/** What a table's frame needs: everything but the rows themselves. */
export type TableState = Omit<ReturnType<typeof useTable>, "rows">;
