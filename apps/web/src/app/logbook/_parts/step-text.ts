"use client";

import { useTranslations } from "next-intl";

import type { LogStep } from "@/lib/logbook";
import { useReasonText } from "@/lib/reasons";

/** One logbook step in words: a state change (and why), the barrier, a gate keeper's decision. */
export function useStepText(): (e: LogStep) => string {
  const t = useTranslations("logbook");
  const { hold } = useReasonText();
  return (e) => {
    const p = e.payload;
    if (e.type === "STATE_CHANGE") {
      const to = String(p.to);
      const state = t.has(`state.${to}`) ? t(`state.${to}`) : to;
      return typeof p.reason === "string"
        ? t("stepWithReason", { state, reason: hold(p.reason) })
        : state;
    }
    if (e.type === "BARRIER") return p.action === "open" ? t("barrierOpen") : t("barrierClose");
    if (e.type === "OVERRIDE") {
      const said = { hold: hold(String(p.hold)), reason: String(p.reason) };
      return p.action === "allow" ? t("allowed", said) : t("rejected", said);
    }
    return e.type;
  };
}
