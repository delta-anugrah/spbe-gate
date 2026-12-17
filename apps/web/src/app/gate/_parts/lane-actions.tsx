"use client";

import { useTranslations } from "next-intl";

import { useModal } from "@/components/modal";
import { edge, type Lane } from "@/lib/api";

import type { Run } from "./run";
import { doneShown } from "./steps";

/** Reset: a pass started by mistake (a tag or the loop by accident) ends and the lane is empty again, after a yes. */
export function ResetButton({ laneId, run }: { laneId: string; run: Run }) {
  const t = useTranslations("gate");
  const { confirm, modal } = useModal();
  async function reset() {
    const yes = await confirm({
      title: t("resetTitle", { lane: laneId }),
      message: t("resetMessage"),
      confirmLabel: t("reset"),
      danger: true,
    });
    if (yes) await run(() => edge.laneReset(laneId));
  }
  return (
    <>
      <button type="button" className="danger" onClick={() => void reset()}>
        {t("reset")}
      </button>
      {modal}
    </>
  );
}

/** Selesai: the vehicle drove through, as a loop would say, or did not come through after all. */
export function DoneButton({ lane, laneId, run }: { lane: Lane; laneId: string; run: Run }) {
  const t = useTranslations("gate");
  if (!doneShown(lane)) return null;
  return (
    <button type="button" onClick={() => void run(() => edge.laneLeave(laneId))}>
      {t("done")}
    </button>
  );
}
