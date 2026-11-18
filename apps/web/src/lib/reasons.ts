"use client";

import { useTranslations } from "next-intl";
import { useMemo } from "react";

import { ApiError } from "./api";

type Params = Record<string, string | number>;

export interface ReasonText {
  reason: (code: string, params?: Params) => string;
  hold: (code: string) => string;
  errorText: (e: unknown) => string;
}

/** Indonesian text for the edge's reason codes, its HOLD codes and flags, and any failed call; stable across renders. */
export function useReasonText(): ReasonText {
  const t = useTranslations("reasons");
  const holds = useTranslations("holds");
  return useMemo(() => {
    const reason = (code: string, params: Params = {}): string =>
      t.has(code) ? t(code, params) : t("unknown"); // the code stays in the server's log, never on screen (spec 5.5)
    return {
      reason,
      hold: (code: string): string => (holds.has(code) ? holds(code) : code),
      errorText: (e: unknown): string =>
        e instanceof ApiError ? reason(e.reason, e.params) : t("unreachable"),
    };
  }, [t, holds]);
}
