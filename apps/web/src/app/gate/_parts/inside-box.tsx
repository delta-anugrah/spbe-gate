"use client";

import { useTranslations } from "next-intl";

import { ButtonIcon } from "@/components/button-icon";
import { useModal } from "@/components/modal";
import type { Lane } from "@/lib/api";
import { call, send } from "@/lib/call";
import { DAY, TIME } from "@/lib/format";
import { REASON_MIN } from "@/lib/reason-min";

import type { Run } from "./run";

const cancelVisit = (laneId: string, visitId: string, reason: string) =>
  call<Lane>(
    `/lanes/${encodeURIComponent(laneId)}/cancel-visit`,
    send("POST", { visit_id: visitId, reason }),
  );

/** Lane IN, idle: a tag of a vehicle still recorded inside starts no pass; the gate keeper may cancel that visit, with a reason, so it can come in again. */
export function InsideBox({
  inside,
  laneId,
  run,
}: {
  inside: NonNullable<Lane["inside"]>;
  laneId: string;
  run: Run;
}) {
  const t = useTranslations("gate");
  const { prompt, modal } = useModal();
  const at = Date.parse(inside.gate_in_at);
  const since = `${DAY.format(at)} ${TIME.format(at)}`;

  async function cancel() {
    const reason = await prompt({
      title: t("cancelVisitTitle", { plate: inside.plate }),
      message: t("cancelVisitMessage"),
      input: { label: t("reason"), placeholder: t("reasonPlaceholder"), minLength: REASON_MIN },
      confirmLabel: t("cancelVisit"),
      danger: true,
    });
    if (reason) await run(() => cancelVisit(laneId, inside.visit_id, reason));
  }

  return (
    <div className="hold">
      <strong>{t("stillInside", { plate: inside.plate, since })}</strong>
      <div className="acts">
        <button className="danger" onClick={() => void cancel()}>
          <ButtonIcon name="close" />
          {t("cancelVisit")}
        </button>
      </div>
      {modal}
    </div>
  );
}
