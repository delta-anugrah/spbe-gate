"use client";

import { useTranslations } from "next-intl";

import { HIDDEN_FLAGS } from "@/lib/flags";
import type { LogStep } from "@/lib/logbook";
import { useReasonText } from "@/lib/reasons";

import { withNoDocumentBy } from "./no-document";
import { isPress, pressText, type Say } from "./press";

/** The logbook's translator as pressText takes it. */
export function usePressSay(): Say {
  const t = useTranslations("logbook");
  return (key, values) => t(key, values);
}

/** A state change's reason worth a word: an old ANPR_MISS is never shown (Abel 2026-12-23). */
const shownReason = (reason: unknown): reason is string =>
  typeof reason === "string" && !HIDDEN_FLAGS.includes(reason);

/** One logbook step in words: a state change (and why), the barrier (a press by hand with its source and result), a gate keeper's decision. */
export function useStepText(): (e: LogStep) => string {
  const t = useTranslations("logbook");
  const { hold } = useReasonText();
  const say = usePressSay();
  return (e) => {
    const p = e.payload;
    if (e.type === "STATE_CHANGE") {
      const to = String(p.to);
      const state = t.has(`state.${to}`) ? t(`state.${to}`) : to;
      if (!shownReason(p.reason)) return state;
      return t("stepWithReason", { state, reason: withNoDocumentBy(hold(p.reason), p) });
    }
    if (e.type === "BARRIER" && isPress(p)) return pressText(say, p);
    if (e.type === "BARRIER") return p.action === "open" ? t("barrierOpen") : t("barrierClose");
    if (e.type === "OVERRIDE") {
      const said = { hold: hold(String(p.hold)), reason: String(p.reason) };
      return p.action === "allow" ? t("allowed", said) : t("rejected", said);
    }
    return e.type;
  };
}
