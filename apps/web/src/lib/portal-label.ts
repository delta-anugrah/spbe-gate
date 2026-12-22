"use client";

import { useTranslations } from "next-intl";
import { useCallback } from "react";

import { portalNumber } from "./barrier";

/** "Gate 1 (masuk & keluar)" for a portal IN-1 and OUT-1 share, else "Palang n" by its place in the edge config. */
export function usePortalLabel(): (lanes: string[], nth: number) => string {
  const t = useTranslations("barriers");
  return useCallback(
    (lanes: string[], nth: number) => {
      const n = portalNumber(lanes);
      return lanes.length > 1 && n !== null ? t("shared", { n }) : t("single", { n: nth });
    },
    [t],
  );
}
