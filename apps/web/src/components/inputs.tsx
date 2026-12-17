import type { InputHTMLAttributes } from "react";

export { DateInput, DateTimeInput } from "./date-input";
export { Select } from "./select";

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
