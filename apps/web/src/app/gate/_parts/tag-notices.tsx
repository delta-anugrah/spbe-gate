"use client";

import { useTranslations } from "next-intl";

import { useModal } from "@/components/modal";
import type { Lane } from "@/lib/api";
import { call, send } from "@/lib/call";
import { loopLostPass, type TagChoice } from "@/lib/lane-hints";

import type { Run } from "./run";

const pickVehicle = (laneId: string, vehicleId: string) =>
  call<Lane>(
    `/lanes/${encodeURIComponent(laneId)}/pick-vehicle`,
    send("POST", { vehicle_id: vehicleId }),
  );

/** HOLD TAG_CHOICE: several registered trucks were read and no plate; the gate keeper taps the one at the gate, strongest tag first, and confirms it. */
export function TagChoices({
  choices,
  laneId,
  run,
}: {
  choices: TagChoice[];
  laneId: string;
  run: Run;
}) {
  const t = useTranslations("gate");
  const { confirm, modal } = useModal();

  async function pick({ vehicle_id, plate }: TagChoice) {
    const sure = await confirm({
      title: t("pickTitle", { plate }),
      message: t("pickMessage"),
      confirmLabel: t("pickConfirm"),
    });
    if (sure) await run(() => pickVehicle(laneId, vehicle_id));
  }

  return (
    <>
      <span>{t("pickHint")}</span>
      <div className="acts">
        {choices.map((c) => (
          <button key={c.vehicle_id} className="primary" onClick={() => void pick(c)}>
            {t("pickChoice", { plate: c.plate, strength: c.strength })}
          </button>
        ))}
      </div>
      {modal}
    </>
  );
}

/** What the lane says about tags it did not act on: an unregistered one, a truck that may have followed through, a truck that just passed, a loop that cannot be read, and the gate's other lane still busy. */
export function TagNotices({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  return (
    <>
      {lane.tailgate && (
        <p className="hold" role="alert">
          {t("tailgate", { plate: lane.tailgate })}
        </p>
      )}
      {lane.unknown_tag && (
        <p className="hold" role="status">
          {t("unknownTag", { epc: lane.unknown_tag })}
        </p>
      )}
      {lane.tag_rest && (
        <p className="hold" role="status">
          {t(lane.tag_rest.plate ? "tagRest" : "tagRestUnknown", {
            plate: lane.tag_rest.plate ?? "",
            left: lane.tag_rest.left_s,
          })}
        </p>
      )}
      {loopLostPass(lane) && (
        <p className="hold" role="alert">
          {t("loopLost")}
        </p>
      )}
      {lane.portal_busy && (
        <p className="hold" role="status">
          {t(lane.direction === "OUT" ? "portalBusyOut" : "portalBusyIn")}
        </p>
      )}
    </>
  );
}
