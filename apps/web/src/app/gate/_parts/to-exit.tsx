"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { useModal } from "@/components/modal";
import type { Lane } from "@/lib/api";
import { call, send } from "@/lib/call";

import type { Run } from "./run";

// answers lane OUT's snapshot: the page moves there (gate-view.tsx, useRun)
const toExit = (laneId: string) =>
  call<Lane>(`/lanes/${encodeURIComponent(laneId)}/to-exit`, send("POST", {}));

/** Lane IN took a truck that may be leaving (it came in unrecorded): asked in a box when the OUT antenna read it first, else a button that says so. It only moves the truck to lane OUT, which still asks for a reason. */
export function ToExit({ lane, laneId, run }: { lane: Lane; laneId: string; run: Run }) {
  const t = useTranslations("gate");
  const { confirm, modal } = useModal();
  const [entering, setEntering] = useState<string | null>(null); // the pass answered "Masuk"
  if (!lane.to_exit) return null;
  const plate = lane.vehicle?.plate ?? "";

  async function leave() {
    const yes = await confirm({
      title: t("toExitTitle", { plate }),
      message: t("toExitMessage"),
      confirmLabel: t("toExitConfirm"),
    });
    if (yes) await run(() => toExit(laneId));
  }

  const button = (
    <button type="button" onClick={() => void leave()}>
      <ButtonIcon name="truck" />
      {t("toExit")}
    </button>
  );
  if (lane.to_exit === "possible" || entering === lane.attempt_id)
    return (
      <div className="row-tools">
        {button}
        {modal}
      </div>
    );
  return (
    <div className="hold" role="status">
      <strong>{t("whichWay", { plate })}</strong>
      <span>{t("whichWayHint")}</span>
      <div className="acts">
        <button type="button" className="primary" onClick={() => setEntering(lane.attempt_id)}>
          <ButtonIcon name="check" />
          {t("entering")}
        </button>
        {button}
      </div>
      {modal}
    </div>
  );
}
