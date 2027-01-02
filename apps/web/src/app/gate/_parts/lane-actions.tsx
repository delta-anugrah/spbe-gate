"use client";

import { useTranslations } from "next-intl";

import { ButtonIcon } from "@/components/button-icon";
import { useModal } from "@/components/modal";
import { edge, type Lane } from "@/lib/api";
import { loopLostPass, loopShortPass } from "@/lib/lane-hints";

import type { Run } from "./run";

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
        <ButtonIcon name="refresh" />
        {t("reset")}
      </button>
      {modal}
    </>
  );
}

/** Selesai: the vehicle drove through, as a loop would say. With a loop that cannot be read it asks first: the edge then keeps the barrier up, so it is lowered by hand; likewise after a loop occupied too briefly, when the truck may still be waiting. Shown only while `canFinish`, one per pass: an unanswered question must not outlive its truck. */
export function DoneButton({ lane, laneId, run }: { lane: Lane; laneId: string; run: Run }) {
  const t = useTranslations("gate");
  const { confirm, modal } = useModal();
  async function done() {
    const lost = loopLostPass(lane);
    const sure =
      !(lost || loopShortPass(lane)) ||
      (await confirm({
        title: t("doneTitle"),
        message: t(lost ? "doneMessage" : "doneShort"),
        confirmLabel: t("doneConfirm"),
      }));
    if (sure) await run(() => edge.laneLeave(laneId));
  }
  return (
    <>
      <button type="button" onClick={() => void done()}>
        <ButtonIcon name="check" />
        {t("done")}
      </button>
      {modal}
    </>
  );
}
