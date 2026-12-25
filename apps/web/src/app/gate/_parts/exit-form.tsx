"use client";

import { useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { edge, type Lane } from "@/lib/api";

import { useDocAmount } from "./amount";
import type { Run } from "./run";

/** The amount taken out: an agent truck's filled cylinders (required, against its LO) or a skid tank's kg (empty: the SPA's, OQ #14). */
export function ExitForm({ lane, laneId, run }: { lane: Lane; laneId: string; run: Run }) {
  const t = useTranslations("gate");
  const [qty, setQty] = useState("");
  const receiving = lane.flow === "RECEIVING";
  const value = qty.trim() === "" ? null : Number(qty);
  const valid = value === null ? receiving : Number.isFinite(value) && value > 0;
  const docAmount = useDocAmount(lane.document);
  const kgLabel = docAmount ? t("receivedKgSpa", { amount: docAmount }) : t("receivedKg");
  const cylLabel = docAmount ? t("cylindersOutLo", { amount: docAmount }) : t("cylindersOut");

  async function submit(e: FormEvent) {
    e.preventDefault();
    await run(() => edge.laneExitQty(laneId, value));
  }

  return (
    <form onSubmit={(e) => void submit(e)}>
      <label className="field">
        <span className="label">{receiving ? kgLabel : cylLabel}</span>
        <input
          type="number"
          name="qty"
          inputMode="decimal"
          min="0"
          step={receiving ? "any" : "1"}
          autoComplete="off"
          required={!receiving}
          value={qty}
          onChange={(e) => setQty(e.target.value)}
        />
      </label>
      <button type="submit" className="primary" disabled={!valid}>
        <ButtonIcon name="barrierUp" />
        {receiving ? t("recordGr") : t("recordGi")}
      </button>
    </form>
  );
}
