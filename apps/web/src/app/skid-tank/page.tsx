"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { NumberInput } from "@/components/inputs";
import { Amount, LoadPanel } from "@/components/load/panel";
import { SkidTank } from "@/components/load/skid-tank";
import { Shell } from "@/components/shell";
import { INT } from "@/lib/format";
import { amountOf, fillRatio, PERCENT } from "@/lib/load";

// Where the picture starts: a 20 000 liter tank a little over half full.
const START = { liters: "12000", capacity: "20000" } as const;
const STEP = 100;

/** Skid tank: the tank filled to the liters set. */
export default function TankPage() {
  const t = useTranslations("load.tank");
  const [liters, setLiters] = useState<string>(START.liters);
  const [capacity, setCapacity] = useState<string>(START.capacity);
  const ratio = fillRatio(amountOf(liters), amountOf(capacity));
  const percent = Math.round(ratio * PERCENT);
  const shown = { liters: INT.format(amountOf(liters)), capacity: INT.format(amountOf(capacity)) };
  const marks = { productText: t("product"), flammable: t("flammable") };
  return (
    <Shell view="tank" title={t("title")} subtitle={t("subtitle")}>
      <LoadPanel
        title={t("panel")}
        summary={t("summary", shown)}
        picture={
          <SkidTank
            ratio={ratio}
            label={`${percent}%`}
            title={t("picture", { percent })}
            marks={marks}
          />
        }
      >
        <Amount
          label={t("liters")}
          value={liters}
          onValue={setLiters}
          max={amountOf(capacity)}
          step={STEP}
        />
        <label className="field">
          <span className="label">{t("capacity")}</span>
          <NumberInput value={capacity} onValue={setCapacity} min={0} step={STEP} />
        </label>
      </LoadPanel>
    </Shell>
  );
}
