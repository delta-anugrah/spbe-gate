"use client";

import { useLocale, useTranslations } from "next-intl";
import { useMemo } from "react";

import { fail, type NoticeText } from "../components/notice";
import { ApiError } from "./api";
import { type Device, FAULT_DEVICE, faultKey } from "./device-fault";

type Params = Record<string, string | number>;

export interface ReasonText {
  reason: (code: string, params?: Params) => string;
  hold: (code: string) => string;
  cause: (hint: string | null) => string | null;
  fault: (device: Device, code: unknown) => string;
  errorText: (e: unknown) => string;
  errorNotice: (e: unknown) => NoticeText; // a failure for <Notice>: the same one twice pops up twice
}

/** Indonesian text for the edge's reason codes, its HOLD codes and flags, a device's failure, and any failed call; stable across renders. */
export function useReasonText(): ReasonText {
  const t = useTranslations("reasons");
  const holds = useTranslations("holds");
  const faults = useTranslations("faults");
  const roles = useTranslations("staffPage.extraRole");
  const locale = useLocale();
  return useMemo(() => {
    // a SOP step's code without the role: name who may do it (staff admin's ROLE_NOT_ALLOWED has no roles and keeps its text)
    const notAllowed = (code: string, params: Params): string | null => {
      if (code !== "ROLE_NOT_ALLOWED" || params.roles === undefined) return null;
      const known = String(params.roles)
        .split(",")
        .filter((role) => roles.has(role));
      if (known.length === 0) return null;
      const names = new Intl.ListFormat(locale, { type: "disjunction" }).format(
        known.map((role) => roles(role)),
      );
      return t("ACTOR_NOT_ALLOWED", { roles: names });
    };
    // "RFID terputus": the device and how it failed, never the edge's exception text
    const fault = (device: Device, code: unknown): string =>
      faults(faultKey(code), { device: faults(`devices.${device}`) });
    const reason = (code: string, params: Params = {}): string => {
      const device = Object.hasOwn(FAULT_DEVICE, code) ? FAULT_DEVICE[code] : undefined;
      if (device && params.fault !== undefined)
        return faults("retry", { text: fault(device, params.fault) });
      const refused = notAllowed(code, params);
      if (refused !== null) return refused;
      // a reason sent without its details (DOCUMENT_IN_USE with no truck known) has a plainer text, <code>_ANY
      const plain = `${code}_ANY`;
      if (Object.keys(params).length === 0 && t.has(plain)) return t(plain);
      return t.has(code) ? t(code, params) : t("unknown"); // the code stays in the server's log, never on screen (spec 5.5)
    };
    const errorText = (e: unknown): string =>
      e instanceof ApiError ? reason(e.reason, e.params) : t("unreachable");
    return {
      reason,
      // a code this build no longer knows (an old logbook flag): a plain word, never the code
      hold: (code: string): string => (holds.has(code) ? holds(code) : holds("other")),
      // "Penyebab: …" for a failed face check's hint; an unknown hint shows nothing rather than "unknown"
      cause: (hint: string | null): string | null =>
        hint !== null && t.has(hint) ? t("cause", { text: t(hint) }) : null,
      fault,
      errorText,
      errorNotice: (e: unknown): NoticeText => fail(errorText(e)),
    };
  }, [t, holds, faults, roles, locale]);
}
