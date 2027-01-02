"use client";

import { useTranslations } from "next-intl";
import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { useFaceCamera } from "@/components/face-camera";
import { fail, Notice, type NoticeText } from "@/components/notice";
import { Loading } from "@/components/perta-pas-mark";
import { Shell } from "@/components/shell";
import { VIEWS } from "@/components/views";
import { edge, type Lane, type LaneInfo, type LaneState, type Vehicle } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";
import { usePoll } from "@/lib/use-poll";

import { DevicePanel } from "./device-panel";
import { BarrierUp, EmergencyButton } from "./emergency";
import { laneToFollow, seenStates } from "./follow";
import { LanePanel } from "./lane-panel";
import type { Run } from "./run";
import { dirClass } from "./steps";
import { VoiceUnlock } from "./voice-unlock";

const POLL_MS = 1000;
const LANE_KEY = "gate-lane";
const subtitleKey = (simulate: boolean, outOnly: boolean) =>
  outOnly ? "outOnlySubtitle" : simulate ? "laneSubtitle" : "liveSubtitle"; // the lane last worked on: back on it after a trip to Proses

/** Into the site (IN) or out of it (OUT): an arrow through a door, drawn like the app's line icons. */
function LaneArrow({ out }: { out: boolean }) {
  return (
    <svg className="lane-arrow" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M14 4h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4" />
      {out ? <path d="M10 12H3m3-4-4 4 4 4" /> : <path d="M3 12h11m-4-4 4 4-4 4" />}
    </svg>
  );
}

function LaneChoices({
  lanes,
  laneId,
  onChoose,
}: {
  lanes: LaneInfo[];
  laneId: string | null;
  onChoose: (id: string) => void;
}) {
  const t = useTranslations("gate");
  if (lanes.length <= 1) return null;
  // a number only when one direction has more than one lane: "Gate masuk 1", "Gate masuk 2"
  const sameWay = (l: LaneInfo) => lanes.filter((o) => o.direction === l.direction).length;
  return (
    <div className="choices lanes" role="group" aria-label={t("lanes")}>
      {lanes.map((l) => (
        <button
          key={l.id}
          className={dirClass(l.direction)}
          aria-pressed={l.id === laneId}
          onClick={() => onChoose(l.id)}
        >
          <LaneArrow out={l.direction === "OUT"} />
          {t(`laneName.${l.direction === "OUT" ? "OUT" : "IN"}`, {
            n:
              sameWay(l) > 1
                ? ` ${lanes.filter((o) => o.direction === l.direction).indexOf(l) + 1}`
                : "",
          })}
        </button>
      ))}
    </div>
  );
}

/** The site's lanes (the one last worked on picked again) and, to simulate tags, the vehicles. */
function useLanes(onNotice: (text: NoticeText) => void, simulate: boolean, outOnly: boolean) {
  const { errorNotice } = useReasonText();
  const [lanes, setLanes] = useState<LaneInfo[]>([]);
  const [laneId, setLaneId] = useState<string | null>(null);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);

  useEffect(() => {
    Promise.all([edge.lanes(), simulate ? edge.vehicles() : Promise.resolve([])])
      .then(([all, vehicleList]) => {
        const laneList = outOnly ? all.filter((l) => l.direction === "OUT") : all;
        setLanes(laneList);
        const last = localStorage.getItem(LANE_KEY);
        setLaneId(laneList.find((l) => l.id === last)?.id ?? laneList[0]?.id ?? null);
        setVehicles(vehicleList);
      })
      .catch((e: unknown) => onNotice(errorNotice(e)));
  }, [onNotice, errorNotice, simulate, outOnly]);

  return { lanes, laneId, setLaneId, vehicles };
}

/** The lane, every second: its timeouts come due on the edge as it is polled. */
function useLane(laneId: string | null) {
  const load = useCallback(() => edge.lane(laneId ?? ""), [laneId]);
  return usePoll(laneId ? load : null, POLL_MS, true);
}

/** The other lanes, polled too: a truck arriving at one of them moves the tablet there (laneToFollow). */
function useFollowLanes(
  lanes: LaneInfo[],
  laneId: string | null,
  lane: Lane | null,
  choose: (id: string) => void,
) {
  const others = useCallback(
    () =>
      Promise.all(lanes.filter((l) => l.id !== laneId).map((l) => edge.lane(l.id))).then((list) =>
        Object.fromEntries(list.map((l) => [l.lane, l.state])),
      ),
    [lanes, laneId],
  );
  const [otherStates] = usePoll<Record<string, LaneState>>(
    laneId && lanes.length > 1 ? others : null,
    POLL_MS,
  );
  const seen = useRef<Record<string, LaneState>>({});
  useEffect(() => {
    if (!otherStates) return;
    const shown = lane && lane.lane === laneId ? lane.state : null;
    const next = laneToFollow(shown, seen.current, otherStates);
    seen.current = seenStates(otherStates, laneId, shown);
    if (next) choose(next);
  }, [otherStates]); // eslint-disable-line react-hooks/exhaustive-deps -- once per poll of the others
}

/** Gate Keluar Saja: starts the idle lane OUT by hand, as its loop would, so the tag of a truck that never came in is taken (SPEC-EDGE §3.3). */
function StartOut({ lane, laneId, run }: { lane: Lane; laneId: string; run: Run }) {
  const t = useTranslations("gate");
  return (
    <section className="panel">
      <p className="hint">{t("startOutHint")}</p>
      <button
        className="primary"
        disabled={lane.state !== "IDLE"}
        onClick={() => void run(() => edge.laneArrive(laneId))}
      >
        <ButtonIcon name="truck" />
        {t("startOut")}
      </button>
    </section>
  );
}

/** The lane shown: with the device simulation under it, or (Gate Keluar Saja) its start button above it. */
function LaneBody({
  lane,
  laneId,
  face,
  run,
  vehicles,
  simulate,
  outOnly,
}: {
  lane: Lane;
  laneId: string;
  face: ReturnType<typeof useFaceCamera>;
  run: Run;
  vehicles: Vehicle[];
  simulate: boolean;
  outOnly: boolean;
}) {
  const panel = <LanePanel lane={lane} laneId={laneId} face={face} run={run} />;
  if (simulate)
    return (
      <div className="stack">
        {panel}
        <DevicePanel lane={lane} laneId={laneId} vehicles={vehicles} run={run} />
      </div>
    );
  if (!outOnly) return panel;
  return (
    <>
      <StartOut lane={lane} laneId={laneId} run={run} />
      {panel}
    </>
  );
}

/** A gate action: the lane it answers is shown, a failure goes to the notice; a second tap while one runs is dropped, and none runs while the last lane poll failed (the screen may show a truck that has left). */
function useRun(
  setNotice: (n: NoticeText) => void,
  setLane: (l: Lane) => void,
  stale: boolean,
): Run {
  const { errorNotice } = useReasonText();
  const running = useRef(false);
  const t = useTranslations("gate");
  return async (action) => {
    if (running.current) return false;
    if (stale) {
      setNotice(fail(t("stale")));
      return false;
    }
    running.current = true;
    setNotice(null);
    try {
      setLane(await action());
      return true;
    } catch (e) {
      setNotice(errorNotice(e));
      return false;
    } finally {
      running.current = false;
    }
  };
}

/** The gate page, with the device simulation (simulate) or without it, as it will run on real devices. The vehicle at a lane, from tag and plate to the open barrier. In (SPEC-EDGE §4.1): its document, its crew's face, the checklist. Out (§4.2): its visit, what was recorded inside, the amount for the Good Received / Good Issue. */
export function GateView({
  view,
  simulate,
  outOnly = false,
  tabs,
}: {
  view: "gate" | "gateLive" | "devGateTest";
  simulate: boolean;
  outOnly?: boolean; // Gate Keluar Saja: lanes OUT only, each started by hand
  tabs?: ReactNode; // Uji Gate: the demo gate or Gate Keluar Saja, above the lanes
}) {
  const t = useTranslations("gate");
  const feature = VIEWS.find((v) => v.id === view)?.feature ?? "gate";
  const [notice, setNotice] = useState<NoticeText>(null);
  const { lanes, laneId, setLaneId, vehicles } = useLanes(setNotice, simulate, outOnly);
  const face = useFaceCamera(setNotice);
  const [lane, setLane, stale] = useLane(laneId);
  useFollowLanes(lanes, laneId, lane, choose);
  // a truck moved to the other lane (to-exit.tsx) answers that lane: the page goes along
  const show = (l: Lane) => (l.lane === laneId ? setLane(l) : choose(l.lane));
  const run = useRun(setNotice, show, stale);

  function choose(id: string) {
    setNotice(null);
    setLane(null); // not the other lane's vehicle while this one loads
    setLaneId(id);
    localStorage.setItem(LANE_KEY, id);
  }

  return (
    <Shell
      view={view}
      title={t(`title.${lanes.find((l) => l.id === laneId)?.direction ?? "none"}`)}
      subtitle={laneId ? t(subtitleKey(simulate, outOnly), { lane: laneId }) : t("laneGeneric")}
      actions={<EmergencyButton feature={feature} />}
    >
      {tabs}
      <LaneChoices lanes={lanes} laneId={laneId} onChoose={choose} />
      <Notice text={notice} />
      <VoiceUnlock lane={lane} />
      {laneId && lane && lane.lane === laneId ? (
        <>
          <BarrierUp {...{ lane, feature, onNotice: setNotice }} />
          <LaneBody {...{ lane, laneId, face, run, vehicles, simulate, outOnly }} />
        </>
      ) : (
        <Loading text={t("loading")} />
      )}
    </Shell>
  );
}
