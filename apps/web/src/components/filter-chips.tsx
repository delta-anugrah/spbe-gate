"use client";

interface FilterChipsProps<T extends string> {
  label: string; // names the row for a screen reader
  value: T;
  onValue: (value: T) => void;
  options: { id: T; label: string; count: number }[]; // "" first: everything
}

/** A list's groups as a row of chips with their counts; an empty group is left out unless it is the one picked. */
export function FilterChips<T extends string>(props: FilterChipsProps<T>) {
  const { label, value, onValue, options } = props;
  return (
    <div className="choices filter-chips" role="group" aria-label={label}>
      {options
        .filter((o) => o.id === "" || o.id === value || o.count > 0)
        .map((o) => (
          <button
            key={o.id}
            type="button"
            aria-pressed={o.id === value}
            onClick={() => onValue(o.id)}
          >
            {o.label} <b>{o.count}</b>
          </button>
        ))}
    </div>
  );
}
