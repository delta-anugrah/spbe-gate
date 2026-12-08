"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { CameraSwitch, FaceView } from "@/components/face-camera";
import type { FaceCamera, Lane } from "@/lib/api";

import { ChecklistForm } from "./checklist-form";
import { Details } from "./details";
import { ExitForm } from "./exit-form";
import { FaceVerdict } from "./face-verdict";
import { HoldBox } from "./hold-box";
import type { Run } from "./run";
import { faceShown, stepOf, stepsOf } from "./steps";

type Tone = "done" | "now" | "stop" | "todo";

// done: a tick on green, now: a dot on amber, stop: a cross on red, todo: an empty ring on grey
const MARK: Record<Tone, ReactNode> = {
  done: <path d="M6 12.5l4 4 8-9" />,
  now: <circle cx="12" cy="12" r="3.5" fill="currentColor" />,
  stop: <path d="M7 7l10 10M17 7L7 17" />,
  todo: null,
};

// lane OUT has no checklist: its gate step is the barrier alone
const hintKey = (s: string, direction: string): string =>
  s === "PASSING" && direction === "OUT" ? "PASSING_OUT" : s;

function StepBar({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  const step = stepOf(lane);
  const stopped = lane.state === "HOLD";
  // the barrier up (opening, the vehicle passing): the gate step is done too
  const opened = lane.state === "OPENING" || lane.state === "PASSING";
  const tone = (k: number): Tone => {
    if (k < step || (opened && k === step)) return "done";
    if (k === step) return stopped ? "stop" : "now";
    return "todo";
  };
  return (
    <ol className="steps" aria-label={t("steps")}>
      {stepsOf(lane).map((s, k) => (
        <li key={s} className={tone(k)} aria-current={k === step ? "step" : undefined}>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="12" r="10" />
            {MARK[tone(k)]}
          </svg>
          <span className="step-text">
            <b>{t(`step.${s}`)}</b>
            <small>{t(`stepHint.${hintKey(s, lane.direction)}`)}</small>
          </span>
        </li>
      ))}
    </ol>
  );
}

function LaneForm({ lane, laneId, run }: { lane: Lane; laneId: string; run: Run }) {
  if (lane.state === "CHECKLIST") return <ChecklistForm lane={lane} laneId={laneId} run={run} />;
  if (lane.state === "EXIT_CHECK")
    return <ExitForm key={lane.visit_id} lane={lane} laneId={laneId} run={run} />;
  return null;
}

/** The crew's face camera, framed green once matched and red when not; no LIVE or lane chips (Abel 2026-12-08). */
function GateFace({ lane, face }: { lane: Lane; face: LanePanelProps["face"] }) {
  const { camera, toggle } = face;
  let tone = "";
  if (lane.face) tone = lane.crew ? " ok" : " bad";
  return (
    <div className={`gate-face${tone}`}>
      <FaceView
        camera={camera}
        bare
        action={<CameraSwitch camera={camera} onClick={() => void toggle()} />}
      >
        <FaceVerdict lane={lane} />
      </FaceView>
    </div>
  );
}

const idleClass = (lane: Lane): string => (lane.state === "IDLE" ? " idle" : "");

interface LanePanelProps {
  lane: Lane;
  laneId: string;
  face: { camera: FaceCamera | null; toggle: () => Promise<void> };
  run: Run;
}

/** The vehicle at the lane: the steps, where it stands, a HOLD to answer, its details, the crew's face (with its on/off switch) and the form due now. */
export function LanePanel({ lane, laneId, face, run }: LanePanelProps) {
  const t = useTranslations("gate");
  const hold = lane.state === "HOLD" ? lane.hold : null;
  const bad = lane.state === "HOLD" || lane.state === "REJECTED";
  return (
    <section className={`panel lane-panel${idleClass(lane)}`}>
      <div className="panel-head">
        <h2>{t("atGate")}</h2>
        <span className={`tag ${lane.barrier === "open" ? "ok" : "warn"}`}>
          {lane.barrier === "open" ? t("barrierOpen") : t("barrierClosed")}
        </span>
      </div>
      <StepBar lane={lane} />
      <p className={`lane-state${bad ? " bad" : ""}`} role="status">
        {t(`state.${lane.state}`)}
      </p>
      {hold && <HoldBox lane={lane} hold={hold} laneId={laneId} run={run} />}
      <div className={faceShown(lane) ? "lane-body with-face" : "lane-body"}>
        <div className="lane-info">
          {lane.state !== "IDLE" && <Details lane={lane} />}
          <LaneForm lane={lane} laneId={laneId} run={run} />
        </div>
        {faceShown(lane) && <GateFace lane={lane} face={face} />}
      </div>
    </section>
  );
}
