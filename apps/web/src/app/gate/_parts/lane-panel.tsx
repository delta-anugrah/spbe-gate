"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { CameraSwitch, FaceView } from "@/components/face-camera";
import { useModal } from "@/components/modal";
import { Picture } from "@/components/viewer";
import { edge, type FaceCamera, type Lane, lanePlatePreviewUrl } from "@/lib/api";

import { ChecklistForm } from "./checklist-form";
import { Details } from "./details";
import { DocumentInput } from "./document-input";
import { ExitForm } from "./exit-form";
import { FaceVerdict } from "./face-verdict";
import { HoldBox } from "./hold-box";
import type { Run } from "./run";
import {
  awaitingNumber,
  dirClass,
  faceResult,
  faceShown,
  identifying,
  stepOf,
  stepsOf,
  type Tone,
  toneOf,
} from "./steps";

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
  const steps = stepsOf(lane);
  const tone = (k: number): Tone => toneOf(lane, k);
  return (
    <ol className="steps" aria-label={t("steps")}>
      {steps.map((s, k) => (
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

/** How one read of the identification looks: in (green), still awaited (amber), missing once held or past (red). */
function readTone(lane: Lane, got: boolean): Tone {
  if (got) return "done";
  if (identifying(lane) && lane.state !== "HOLD") return "now";
  return "stop";
}

/** The identification's two reads, RFID and plate camera, each ticked once in, so the gate keeper sees which one is still missing (Abel 2026-12-16). */
function IdChecks({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  if (lane.state === "IDLE") return null;
  const reads = [
    { key: "rfid", value: lane.rfid_epc },
    { key: "plate", value: lane.plate },
  ];
  return (
    <ul className="steps id-checks" aria-label={t("idChecks")}>
      {reads.map((r) => {
        const tone = readTone(lane, r.value !== null);
        return (
          <li key={r.key} className={tone}>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="12" r="10" />
              {MARK[tone]}
            </svg>
            <span className="step-text">
              <b>{t(`idCheck.${r.key}`)}</b>
              <small>{r.value ?? t(tone === "now" ? "idWaiting" : "idMissing")}</small>
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** Reset: a pass started by mistake (a tag or the loop by accident) ends and the lane is empty again, after a yes. */
function ResetButton({ laneId, run }: { laneId: string; run: Run }) {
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

function LaneForm({ lane, laneId, run }: { lane: Lane; laneId: string; run: Run }) {
  if (awaitingNumber(lane)) return <DocumentInput lane={lane} laneId={laneId} run={run} />;
  if (lane.state === "CHECKLIST") return <ChecklistForm lane={lane} laneId={laneId} run={run} />;
  if (lane.state === "EXIT_CHECK")
    return <ExitForm key={lane.visit_id} lane={lane} laneId={laneId} run={run} />;
  return null;
}

/** The crew's face camera, framed green once matched and red when not; no LIVE or lane chips (Abel 2026-12-08). */
function GateFace({ lane, face }: { lane: Lane; face: LanePanelProps["face"] }) {
  const { camera, toggle, flip } = face;
  let tone = "";
  if (lane.face) tone = lane.crew ? " ok" : " bad";
  return (
    <div className={`gate-face${tone}`}>
      <FaceView
        camera={camera}
        bare
        checking={lane.state === "FACE_CHECK"}
        result={faceResult(lane)}
        action={<CameraSwitch camera={camera} onClick={() => void toggle()} onFlip={flip} />}
      >
        <FaceVerdict lane={lane} />
      </FaceView>
    </div>
  );
}

/** The lane's plate camera, small, so the gate keeper sees the truck the plate is read from (Abel 2026-12-16). */
function PlatePreview({ laneId }: { laneId: string }) {
  const t = useTranslations("gate");
  return (
    <figure className="plate-preview">
      <Picture src={lanePlatePreviewUrl(laneId)} alt={t("platePreview")} />
      <figcaption>{t("platePreview")}</figcaption>
    </figure>
  );
}

const idleClass = (lane: Lane): string => (lane.state === "IDLE" ? " idle" : "");

/** The body's class: the face beside the details, and on a narrow screen (the portrait tablet) above them while the face step is lit. */
function bodyClass(lane: Lane): string {
  if (!faceShown(lane)) return "lane-body";
  const atFace = stepsOf(lane)[stepOf(lane)] === "FACE_CHECK";
  return atFace ? "lane-body with-face face-first" : "lane-body with-face";
}
interface LanePanelProps {
  lane: Lane;
  laneId: string;
  face: { camera: FaceCamera | null; toggle: () => Promise<void>; flip: () => void };
  run: Run;
}

/** The vehicle at the lane: the steps, where it stands, a HOLD to answer, its details, the crew's face (with its on/off switch) and the form due now. */
export function LanePanel({ lane, laneId, face, run }: LanePanelProps) {
  const t = useTranslations("gate");
  const hold = lane.state === "HOLD" ? lane.hold : null;
  const bad = lane.state === "HOLD" || lane.state === "REJECTED";
  return (
    <section className={`panel lane-panel ${dirClass(lane.direction)}${idleClass(lane)}`}>
      <div className="panel-head">
        <h2>{t("atGate")}</h2>
        <span className="row-tools">
          <span className={`tag ${lane.barrier === "open" ? "ok" : "warn"}`}>
            {lane.barrier === "open" ? t("barrierOpen") : t("barrierClosed")}
          </span>
          {lane.state !== "IDLE" && <ResetButton laneId={laneId} run={run} />}
        </span>
      </div>
      <StepBar lane={lane} />
      <IdChecks lane={lane} />
      <p className={`lane-state${bad ? " bad" : ""}`} role="status">
        {t(`state.${lane.state}`)}
      </p>
      {hold && <HoldBox lane={lane} hold={hold} laneId={laneId} run={run} />}
      <div className={bodyClass(lane)}>
        <div className="lane-info">
          <PlatePreview laneId={laneId} />
          {lane.state !== "IDLE" && <Details lane={lane} />}
          <LaneForm lane={lane} laneId={laneId} run={run} />
        </div>
        {faceShown(lane) && <GateFace lane={lane} face={face} />}
      </div>
    </section>
  );
}
