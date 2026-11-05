"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { NumberInput } from "@/components/inputs";
import { Shell } from "@/components/shell";
import { INT } from "@/lib/format";
import { BED_SIZE, fillRatio, layersOf, PERCENT } from "@/lib/load";

import { AgentTruck } from "./_parts/agent-truck";
import { SkidTank } from "./_parts/skid-tank";

// Where the pictures start: a tank a little over half full, a truck half loaded.
const START = { liters: "12000", capacity: "20000", cylinders: "280" } as const;
const STEP = { liters: 100, cylinders: 1 } as const;

const amountOf = (text: string): number => Math.max(Number(text) || 0, 0);

interface AmountProps {
  label: string;
  value: string;
  onValue: (value: string) => void;
  max: number;
  step: number;
}

/** A number and a slider for the same amount; the slider is for the finger, the field for the keys. */
function Amount({ label, value, onValue, max, step }: AmountProps) {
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

function TankPanel() {
  const t = useTranslations("load.tank");
  const [liters, setLiters] = useState<string>(START.liters);
  const [capacity, setCapacity] = useState<string>(START.capacity);
  const ratio = fillRatio(amountOf(liters), amountOf(capacity));
  const percent = Math.round(ratio * PERCENT);
  const shown = { liters: INT.format(amountOf(liters)), capacity: INT.format(amountOf(capacity)) };
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("title")}</h2>
        <span className="load-pill">{t("summary", shown)}</span>
      </div>
      <div className="load-stage">
        <SkidTank ratio={ratio} label={`${percent}%`} title={t("picture", { percent })} />
      </div>
      <div className="load-controls">
        <Amount
          label={t("liters")}
          value={liters}
          onValue={setLiters}
          max={amountOf(capacity)}
          step={STEP.liters}
        />
        <label className="field">
          <span className="label">{t("capacity")}</span>
          <NumberInput value={capacity} onValue={setCapacity} min={0} step={STEP.liters} />
        </label>
      </div>
    </section>
  );
}

function TruckPanel() {
  const t = useTranslations("load.truck");
  const [cylinders, setCylinders] = useState<string>(START.cylinders);
  const count = Math.min(Math.floor(amountOf(cylinders)), BED_SIZE);
  const shown = { count: INT.format(count), max: INT.format(BED_SIZE), layers: layersOf(count) };
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("title")}</h2>
        <span className="load-pill">{t("summary", shown)}</span>
      </div>
      <div className="load-stage">
        <AgentTruck count={count} label={t("label", shown)} title={t("picture", shown)} />
      </div>
      <div className="load-controls">
        <Amount
          label={t("count")}
          value={cylinders}
          onValue={setCylinders}
          max={BED_SIZE}
          step={STEP.cylinders}
        />
      </div>
      {amountOf(cylinders) > BED_SIZE && <p className="load-full">{t("full", shown)}</p>}
    </section>
  );
}

/** Muatan: a skid tank filled to the liters set, an agent truck loaded with the cylinders set. */
export default function LoadPage() {
  const t = useTranslations("load");
  return (
    <Shell view="load" title={t("title")} subtitle={t("subtitle")}>
      <div className="columns even">
        <TankPanel />
        <TruckPanel />
      </div>
    </Shell>
  );
}
