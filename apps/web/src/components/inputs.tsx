import type { InputHTMLAttributes } from "react";

import { DAY } from "@/lib/format";

type Base = Omit<InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "type">;

interface ValueProps extends Base {
  value: string;
  onValue: (value: string) => void;
}

/** A text field that reports its value; no browser autofill (the gate tablet is shared). */
export function TextInput({ value, onValue, ...rest }: ValueProps) {
  return (
    <input
      type="text"
      autoComplete="off"
      {...rest}
      value={value}
      onChange={(e) => onValue(e.target.value)}
    />
  );
}

/** A number field kept as text, so an empty field stays empty until something is typed. */
export function NumberInput({ value, onValue, ...rest }: ValueProps) {
  return (
    <input
      type="number"
      inputMode="decimal"
      step="any"
      autoComplete="off"
      {...rest}
      value={value}
      onChange={(e) => onValue(e.target.value)}
    />
  );
}

/** The app's one date field: the day as the gate reads it (16 Des 2026, WIB) with a calendar icon, over the platform's own picker, which a tap anywhere on it opens. Value: YYYY-MM-DD, empty for none. */
export function DateInput({ value, onValue, placeholder = "–", ...rest }: ValueProps) {
  return (
    <span className="date-input">
      <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
        <rect x="3.5" y="5" width="17" height="15" rx="2.5" />
        <path d="M3.5 10h17M8 3v4M16 3v4" />
      </svg>
      <span className={value ? undefined : "muted"} aria-hidden="true">
        {value ? DAY.format(new Date(`${value}T00:00:00+07:00`)) : placeholder}
      </span>
      <input
        type="date"
        autoComplete="off"
        {...rest}
        value={value}
        onChange={(e) => onValue(e.target.value)}
        onClick={(e) => e.currentTarget.showPicker()}
      />
    </span>
  );
}
