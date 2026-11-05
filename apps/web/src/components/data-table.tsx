import type { ReactNode } from "react";

interface DataTableProps {
  title: string;
  count?: string;
  columns: string[]; // plus one unnamed column at the end, for the row's buttons
  buttons?: boolean; // false: the rows have none, so no column for them
  empty: string | null; // shown instead of the table while there are no rows
  add?: { label: string; onClick: () => void };
  tools?: ReactNode; // other controls for the head: a day picker, a reload button
  children: ReactNode; // the rows
}

/** A panel with one table of records, their count, and the controls in its head (the add button opens the form). */
export function DataTable(props: DataTableProps) {
  const { title, count, columns, buttons = true, empty, add, tools, children } = props;
  return (
    <section className="panel table-panel">
      <div className="table-head">
        <div>
          <h2>{title}</h2>
          {count && <p className="muted">{count}</p>}
        </div>
        <div className="table-tools">
          {tools}
          {add && (
            <button type="button" className="primary" onClick={add.onClick}>
              <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
                <path d="M12 5v14M5 12h14" />
              </svg>
              {add.label}
            </button>
          )}
        </div>
      </div>
      {empty === null ? (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                {columns.map((c) => (
                  <th key={c}>{c}</th>
                ))}
                {buttons && <th />}
              </tr>
            </thead>
            <tbody>{children}</tbody>
          </table>
        </div>
      ) : (
        <p className="table-empty muted">{empty}</p>
      )}
    </section>
  );
}
