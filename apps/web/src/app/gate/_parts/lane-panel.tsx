"use client";

import { useTranslations } from "next-intl";

import { CameraSwitch, FaceView } from "@/components/face-camera";
import type { FaceCamera, Lane } from "@/lib/api";

import { ChecklistForm } from "./checklist-form";
import { Details } from "./details";
import { ExitForm } from "./exit-form";
import { FaceVerdict } from "./face-verdict";
import { HoldBox } from "./hold-box";
import type { Run } from "./run";
import { faceResult, faceShown, stepOf, stepsOf } from "./steps";

function StepBar({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  const step = stepOf(lane);
  const stopped = lane.state === "HOLD";
  const tone = (k: number): string | undefined => {
    if (k < step) return "done";
    if (k === step) return stopped ? "stop" : "now";
    return undefined;
  };
  return (
    <ol className="steps" aria-label={t("steps")}>
      {stepsOf(lane).map((s, k) => (
        <li key={s} className={tone(k)}>
          {t(`step.${s}`)}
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

interface LanePanelProps {
  lane: Lane;
  laneId: string;
  face: { camera: FaceCamera | null; toggle: () => Promise<void>; flip: () => void };
  run: Run;
}

/** The vehicle at the lane: the steps, where it stands, a HOLD to answer, its details, the crew's face (with its on/off switch) and the form due now. */
export function LanePanel({ lane, laneId, face, run }: LanePanelProps) {
  const { camera, toggle, flip } = face;
  const t = useTranslations("gate");
  const hold = lane.state === "HOLD" ? lane.hold : null;
  const bad = lane.state === "HOLD" || lane.state === "REJECTED";
  return (
    <section className="panel">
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
      {lane.state !== "IDLE" && <Details lane={lane} />}
      {faceShown(lane) && (
        <div className="gate-face">
          <CameraSwitch camera={camera} onClick={() => void toggle()} onFlip={flip} />
          <FaceView
            camera={camera}
            checking={lane.state === "FACE_CHECK"}
            result={faceResult(lane)}
          >
            <FaceVerdict lane={lane} />
          </FaceView>
        </div>
      )}
      <LaneForm lane={lane} laneId={laneId} run={run} />
    </section>
  );
}
