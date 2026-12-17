"use client";

import { useTranslations } from "next-intl";

import type { Lane } from "@/lib/api";

/** One lane used both ways (IN and OUT on the same barriers): a vehicle read here while the other direction goes through waits, its pass starting by itself once the lane is clear; and a barrier open with no vehicle on the loop, for Selesai. */
export function GateNotices({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  const waiting = lane.waiting;
  return (
    <>
      {waiting && (
        <div className="hold">
          <strong>{t("waiting", { plate: waiting.plate ?? t("waitingUnknown") })}</strong>
          <p>{t("waitingHint")}</p>
        </div>
      )}
      {lane.loop_missed && <p className="hold">{t("loopMissed")}</p>}
    </>
  );
}
