"use client";

import { useTranslations } from "next-intl";

import { ButtonIcon } from "@/components/button-icon";
import { useModal } from "@/components/modal";
import type { Lane } from "@/lib/api";
import { call, send } from "@/lib/call";
import { loopLostPass, loopShortPass, type TagChoice, type TagRest } from "@/lib/lane-hints";

import type { Run } from "./run";

const pickVehicle = (laneId: string, vehicleId: string) =>
  call<Lane>(
    `/lanes/${encodeURIComponent(laneId)}/pick-vehicle`,
    send("POST", { vehicle_id: vehicleId }),
  );

const skipRest = (laneId: string, plate: string | null) =>
  call<Lane>(`/lanes/${encodeURIComponent(laneId)}/skip-rest`, send("POST", { plate }));

/** A tag of a truck that just passed: how long it still rests, and the way to take it at once, after a yes (the OUT antenna also reads the truck that just went in). */
function RestNotice({ rest, laneId, run }: { rest: TagRest; laneId: string; run: Run }) {
  const t = useTranslations("gate");
  const { confirm, modal } = useModal();

  async function skip() {
    const sure = await confirm({
      title: t("skipRestTitle", { plate: rest.plate ?? "" }),
      message: t("skipRestMessage"),
      confirmLabel: t("skipRestConfirm"),
    });
    if (sure) await run(() => skipRest(laneId, rest.plate));
  }

  return (
    <div className="hold">
      <span role="status">
        {t(rest.plate ? "tagRest" : "tagRestUnknown", {
          plate: rest.plate ?? "",
          left: rest.left_s,
        })}
      </span>
      <div className="acts">
        <button type="button" onClick={() => void skip()}>
          <ButtonIcon name="next" />
          {t("skipRest")}
        </button>
      </div>
      {modal}
    </div>
  );
}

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

/** What the lane says about tags it did not act on: an unregistered one, a truck that may have followed through, a truck that just passed, a loop that cannot be read or was occupied too briefly, and the gate's other lane still busy. */
export function TagNotices({ lane, laneId, run }: { lane: Lane; laneId: string; run: Run }) {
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
        <RestNotice key={lane.tag_rest.plate} rest={lane.tag_rest} laneId={laneId} run={run} />
      )}
      {loopLostPass(lane) && (
        <p className="hold" role="alert">
          {t("loopLost")}
        </p>
      )}
      {loopShortPass(lane) && !loopLostPass(lane) && (
        <p className="hold" role="status">
          {t("loopShort")}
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
