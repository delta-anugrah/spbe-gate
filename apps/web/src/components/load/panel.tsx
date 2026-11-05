import type { ReactNode } from "react";

import { NumberInput } from "@/components/inputs";
import { amountOf } from "@/lib/load";

interface LoadPanelProps {
  title: string;
  summary: string;
  picture: ReactNode;
  children: ReactNode;
}

/** A load picture with its summary above and the fields that change it below. */
export function LoadPanel({ title, summary, picture, children }: LoadPanelProps) {
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{title}</h2>
        <span className="load-pill">{summary}</span>
      </div>
      <div className="load-stage">{picture}</div>
      <div className="load-controls">{children}</div>
    </section>
  );
}

interface AmountProps {
  label: string;
  value: string;
  onValue: (value: string) => void;
  max: number;
  step: number;
}

/** A number and a slider for the same amount; the slider is for the finger, the field for the keys. */
export function Amount({ label, value, onValue, max, step }: AmountProps) {
  return (
    <label className="field">
      <span className="label">{label}</span>
      <NumberInput value={value} onValue={onValue} min={0} max={max} step={step} />
      <input
        type="range"
        min={0}
        max={max}
        step={step}
        value={Math.min(amountOf(value), max)}
        onChange={(e) => onValue(e.target.value)}
        aria-hidden="true"
        tabIndex={-1}
      />
    </label>
  );
}
