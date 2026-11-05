import type { ReactNode } from "react";

interface DataTableProps {
  title: string;
  count: string;
  columns: string[]; // plus one unnamed column at the end, for the row's buttons
  empty: string | null; // shown instead of the table while there are no rows
  add: { label: string; onClick: () => void };
  children: ReactNode; // the rows
}

/** A panel with one table of records, their count, and the button that opens the add form. */
export function DataTable({ title, count, columns, empty, add, children }: DataTableProps) {
  return (
    <section className="panel table-panel">
      <div className="panel-head">
        <h2>{title}</h2>
        <span className="muted">{count}</span>
        <button type="button" className="primary" onClick={add.onClick}>
          {add.label}
        </button>
      </div>
      {empty === null ? (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                {columns.map((c) => (
                  <th key={c}>{c}</th>
                ))}
                <th />
              </tr>
            </thead>
            <tbody>{children}</tbody>
          </table>
        </div>
      ) : (
        <p className="muted">{empty}</p>
      )}
    </section>
  );
}
