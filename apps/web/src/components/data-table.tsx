"use client";

import { useTranslations } from "next-intl";
import { type ReactNode, useLayoutEffect, useRef } from "react";

import { pageWindow } from "@/lib/arrange";
import { PAGE_SIZES, type TableState } from "@/lib/use-table";
import { ButtonIcon } from "./button-icon";
import { Select } from "./inputs";

interface DataTableProps {
  title: string;
  count?: string;
  table: TableState; // the columns, the search, the sort and the page (lib/use-table.ts)
  buttons?: boolean; // false: the rows have none, so no column for them
  empty: string | null; // shown instead of the table while there are no rows at all
  add?: { label: string; onClick: () => void };
  filter?: ReactNode; // the groups to show, over the search (filter-chips.tsx)
  tools?: ReactNode; // other controls for the head: a day picker, a reload button
  children: ReactNode; // the rows of the current page
}

function TableHead({
  title,
  count,
  add,
  tools,
}: Pick<DataTableProps, "title" | "count" | "add" | "tools">) {
  return (
    <div className="table-head">
      <div>
        <h2>{title}</h2>
        {count && <p className="muted">{count}</p>}
      </div>
      <div className="table-tools">
        {tools}
        {add && (
          <button type="button" className="primary" onClick={add.onClick}>
            <ButtonIcon name="plus" />
            {add.label}
          </button>
        )}
      </div>
    </div>
  );
}

/** The search box and how many rows a page shows. */
function TableToolbar({ table }: { table: TableState }) {
  const t = useTranslations("table");
  return (
    <div className="table-toolbar">
      <label className="table-search">
        <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="11" cy="11" r="7" />
          <path d="M20 20l-4-4" />
        </svg>
        <input
          type="search"
          name="q"
          autoComplete="off"
          placeholder={t("search")}
          aria-label={t("search")}
          value={table.query}
          onChange={(e) => table.search(e.target.value)}
        />
      </label>
      <label className="table-size">
        <span>{t("show")}</span>
        <Select name="size" value={table.size} onValue={(v) => table.resize(Number(v))}>
          {PAGE_SIZES.map((n) => (
            <option key={n} value={n}>
              {n}
            </option>
          ))}
        </Select>
        <span>{t("rows")}</span>
      </label>
    </div>
  );
}

/** A column head that sorts the table: up, down, then back to the order the rows came in. */
function SortHead({ head, table }: { head: TableState["heads"][number]; table: TableState }) {
  const on = table.sort?.key === head.key;
  const order = on ? (table.sort?.desc ? "descending" : "ascending") : "none";
  return (
    <th aria-sort={order}>
      {/* h-10 is the tablet tap target; the negative margin lets it spill into the cell's padding, so the row stays as tall as before */}
      <button
        type="button"
        className="th-sort h-10 -my-[11px]"
        onClick={() => table.sortBy(head.key)}
      >
        {head.label}
        <svg className="icon sort-icon" viewBox="0 0 24 24" aria-hidden="true">
          <path className="up" d="M8 10l4-4 4 4" />
          <path className="down" d="M8 14l4 4 4-4" />
        </svg>
      </button>
    </th>
  );
}

/** Which rows are shown out of how many, and the pages. */
function TableFooter({ table }: { table: TableState }) {
  const t = useTranslations("table");
  if (table.total === 0) return null;
  const to = Math.min(table.start + table.size, table.total);
  return (
    <div className="table-foot">
      <span className="muted">
        {t("showing", { from: table.start + 1, to, total: table.total })}
      </span>
      <nav className="pager" aria-label={t("pages")}>
        <button
          type="button"
          aria-label={t("prev")}
          disabled={table.page === 1}
          onClick={() => table.goTo(table.page - 1)}
        >
          ‹
        </button>
        {pageWindow(table.page, table.pages).map((p) => (
          <button
            key={p}
            type="button"
            aria-current={p === table.page ? "page" : undefined}
            onClick={() => table.goTo(p)}
          >
            {p}
          </button>
        ))}
        <button
          type="button"
          aria-label={t("next")}
          disabled={table.page === table.pages}
          onClick={() => table.goTo(table.page + 1)}
        >
          ›
        </button>
      </nav>
    </div>
  );
}

/** Names each cell after its column (data-label), which the card layout of a narrow screen shows (globals.css). */
function useCellLabels(heads: TableState["heads"]) {
  const body = useRef<HTMLTableSectionElement>(null);
  useLayoutEffect(() => {
    for (const row of body.current?.rows ?? []) {
      for (const [i, cell] of [...row.cells].entries()) {
        const head = heads[i];
        if (head && cell.colSpan === 1) cell.dataset.label = head.label;
      }
    }
  });
  return body;
}

/** A panel with one table of records: its head (count, add button), a search, sortable columns and pages. */
export function DataTable(props: DataTableProps) {
  const { table, buttons = true, empty, children } = props;
  const t = useTranslations("table");
  const body = useCellLabels(table.heads);
  const span = table.heads.length + (buttons ? 1 : 0);
  const query = table.query.trim(); // nothing found is said only for a search
  return (
    <section className="panel table-panel">
      <TableHead title={props.title} count={props.count} add={props.add} tools={props.tools} />
      {empty === null ? (
        <>
          {props.filter}
          <TableToolbar table={table} />
          <div className="table-wrap">
            <table className="table cards">
              <thead>
                <tr>
                  {table.heads.map((h) => (
                    <SortHead key={h.key} head={h} table={table} />
                  ))}
                  {buttons && <th />}
                </tr>
              </thead>
              <tbody ref={body}>
                {table.total > 0 && children}
                {table.total === 0 && (query || props.filter) && (
                  <tr>
                    <td colSpan={span} className="table-none">
                      {query ? t("noMatch", { query }) : t("noneHere")}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <TableFooter table={table} />
        </>
      ) : (
        <p className="table-empty muted">{empty}</p>
      )}
    </section>
  );
}
