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
    const reason = (code: string, params: Params = {}): string => {
      // a reason sent without its details (DOCUMENT_IN_USE with no truck known) has a plainer text, <code>_ANY
      const plain = `${code}_ANY`;
      if (Object.keys(params).length === 0 && t.has(plain)) return t(plain);
      return t.has(code) ? t(code, params) : t("unknown"); // the code stays in the server's log, never on screen (spec 5.5)
    };
    return {
      reason,
      // a code this build no longer knows (an old logbook flag): a plain word, never the code
      hold: (code: string): string => (holds.has(code) ? holds(code) : holds("other")),
      errorText: (e: unknown): string =>
        e instanceof ApiError ? reason(e.reason, e.params) : t("unreachable"),
    };
  }, [t, holds]);
}
