"use client";

import { useTranslations } from "next-intl";
import { type ReactNode, useEffect, useRef, useState } from "react";

import { CameraSwitch, FaceView } from "@/components/face-camera";
import { EvidencePhoto, lanePhotoUrl } from "@/components/evidence-photo";
import { FaceMark } from "@/components/face-mark";
import { Picture } from "@/components/viewer";
import { edge, type FaceCamera, type Lane } from "@/lib/api";

import { ChecklistForm } from "./checklist-form";
import { Details } from "./details";
import { DocumentInput } from "./document-input";
import { ExitForm } from "./exit-form";
import { FaceVerdict } from "./face-verdict";
import { GateNotices } from "./gate-notices";
import { HoldBox } from "./hold-box";
import { InsideBox } from "./inside-box";
import { DoneButton, ResetButton } from "./lane-actions";
import type { Run } from "./run";
import { type Act, ChecklistCard, SopExtras, useAct } from "./sop-card";
import { SopExit } from "./sop-exit";
import {
  apdTickSent,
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

/** Whether this pass reads the plate: lane IN always, lane OUT only with "Cek plat di gate keluar" on. */
const platePass = (lane: Lane): boolean => lane.direction === "IN" || lane.exit_plate_check;

// lane OUT has no checklist: its gate step is the barrier alone; without the plate, the tag alone
function hintKey(s: string, lane: Lane): string {
  if (s === "PASSING" && lane.direction === "OUT") return "PASSING_OUT";
  return s === "IDENTIFYING" && !platePass(lane) ? "IDENTIFYING_RFID" : s;
}

function StepBar({ lane, apd }: { lane: Lane; apd: boolean }) {
  const t = useTranslations("gate");
  if (lane.sop && lane.checklist.length > 0) return <ChecklistCard lane={lane} apd={apd} />; // SOP-OPS-002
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
            <b>
              {t(`step.${s}`)}
              {s === "IDENTIFYING" &&
                lane.state !== "IDLE" &&
                ` ${t("idCount", { n: readsIn(lane), total: idReads(lane).length })}`}
            </b>
            <small>{t(`stepHint.${hintKey(s, lane)}`)}</small>
          </span>
        </li>
      ))}
    </ol>
  );
}

/** The state line's text key; a tag-only identification says so. */
const stateKey = (lane: Lane): string =>
  lane.state === "IDENTIFYING" && !platePass(lane) ? "IDENTIFYING_RFID" : lane.state;

/** Identification's reads: RFID, and the plate when this pass reads it. */
const idReads = (lane: Lane): { key: string; value: string | null }[] => [
  { key: "rfid", value: lane.rfid_epc },
  ...(platePass(lane) ? [{ key: "plate", value: lane.plate }] : []),
];

/** How many of identification's reads are in. */
const readsIn = (lane: Lane): number => idReads(lane).filter((r) => r.value !== null).length;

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
  const reads = idReads(lane);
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

const SOP_EXIT = new Set(["bast", "verify"]); // lane OUT under SOP-OPS-002: these replace the plain amount form

interface LaneFormProps {
  lane: Lane;
  laneId: string;
  run: Run;
  act: Act;
  apd: boolean;
  onApd: (apd: boolean) => void;
}

function LaneForm({ lane, laneId, run, act, apd, onApd }: LaneFormProps) {
  if (awaitingNumber(lane)) return <DocumentInput lane={lane} laneId={laneId} run={run} />;
  if (lane.state === "EXIT_CHECK" && lane.checklist.some((r) => SOP_EXIT.has(r.key)))
    return <SopExit lane={lane} laneId={laneId} run={run} act={act} />;
  if (lane.state === "CHECKLIST")
    return <ChecklistForm lane={lane} laneId={laneId} run={run} apd={apd} onApd={onApd} />;
  if (lane.state === "EXIT_CHECK")
    return <ExitForm key={lane.visit_id} lane={lane} laneId={laneId} run={run} />;
  return null;
}

const FACE_HOLD_MS = 3000; // a matched face stays up front this long, its tick on (Abel 2026-12-16)

/** True from the face step until 3 s after it passed with a matched crew: the gate keeper sees the match before the camera moves down. */
function useFaceUpFront(lane: Lane): { upFront: boolean; matched: boolean } {
  const atFace = faceShown(lane) && stepsOf(lane)[stepOf(lane)] === "FACE_CHECK";
  const [matched, setMatched] = useState(false);
  const was = useRef(atFace);
  useEffect(() => {
    if (was.current && !atFace && lane.crew !== null) setMatched(true);
    was.current = atFace;
  }, [atFace, lane.crew]);
  useEffect(() => {
    if (!matched) return;
    const timer = setTimeout(() => setMatched(false), FACE_HOLD_MS);
    return () => clearTimeout(timer);
  }, [matched]);
  return { upFront: atFace || matched, matched };
}

/** The crew's face camera, framed green once matched and red when not; no LIVE or lane chips (Abel 2026-12-08). */
function GateFace({
  lane,
  face,
  matched,
}: {
  lane: Lane;
  face: LanePanelProps["face"];
  matched: boolean;
}) {
  const { camera, toggle, flip } = face;
  let tone = "";
  if (lane.face) tone = lane.crew ? " ok" : " bad";
  return (
    <div className={`gate-face${tone}${matched ? " matched" : ""}`}>
      <FaceView
        camera={camera}
        bare
        checking={lane.state === "FACE_CHECK"}
        result={faceResult(lane)}
        action={<CameraSwitch camera={camera} onClick={() => void toggle()} onFlip={flip} />}
      >
        <FaceVerdict lane={lane} />
        {matched && <FaceMark result="ok" />}
      </FaceView>
    </div>
  );
}

// the lane's plate camera, not analysed: the Gate page's small preview
const lanePlatePreviewUrl = (lane: string) => `/api/lanes/${encodeURIComponent(lane)}/plate.mjpg`;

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

/** This pass's evidence photos as they are taken: the plate once read, the face once matched (Abel 2026-12-16). */
function PassPhotos({ lane, laneId }: { lane: Lane; laneId: string }) {
  const t = useTranslations("gate");
  const attempt = lane.attempt_id;
  if (attempt === null) return null;
  return (
    <>
      {lane.plate !== null && (
        <EvidencePhoto src={lanePhotoUrl(laneId, attempt, "plate")} caption={t("photoPlate")} />
      )}
      {lane.crew !== null && (
        <EvidencePhoto src={lanePhotoUrl(laneId, attempt, "face")} caption={t("photoFace")} />
      )}
    </>
  );
}

/** The plate camera and this pass's photos side by side, one row (Abel 2026-12-16). */
function CameraRow({ lane, laneId }: { lane: Lane; laneId: string }) {
  return (
    <div className="camera-row">
      <PlatePreview laneId={laneId} />
      <PassPhotos lane={lane} laneId={laneId} />
    </div>
  );
}

/** Face ID done: the matched driver in place of the camera, once its 3 s up front are over (Abel 2026-12-16). */
function FaceDone({ crew }: { crew: { code: string; name: string } }) {
  const t = useTranslations("gate");
  return (
    <div className="face-done" role="status">
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <circle cx="12" cy="12" r="10" />
        {MARK.done}
      </svg>
      <span>
        <small>{t("faceDone")}</small>
        <b>{t("crewLine", { name: crew.name, code: crew.code })}</b>
      </span>
    </div>
  );
}

/** Where the face camera sits: the camera until the crew is matched (and 3 s after), then the matched driver. */
function FaceSlot({
  lane,
  face,
  upFront,
  matched,
}: {
  lane: Lane;
  face: LanePanelProps["face"];
  upFront: boolean;
  matched: boolean;
}) {
  if (lane.crew !== null && !upFront && lane.direction === "IN")
    return <FaceDone crew={lane.crew} />;
  if (upFront || faceShown(lane)) return <GateFace lane={lane} face={face} matched={matched} />;
  return null;
}

const idleClass = (lane: Lane): string => (lane.state === "IDLE" ? " idle" : "");

/** The body's class: the face beside the details, and on a narrow screen (the portrait tablet) above them while the face step is lit and just after a match. */
function bodyClass(shown: boolean, upFront: boolean): string {
  if (!shown) return "lane-body";
  return upFront ? "lane-body with-face face-first" : "lane-body with-face";
}
interface LanePanelProps {
  lane: Lane;
  laneId: string;
  face: { camera: FaceCamera | null; toggle: () => Promise<void>; flip: () => void };
  run: Run;
}

/** The panel's title, the barrier and, while the lane is busy, Reset; Selesai ends a lane IN pass the way the loop would, on a lane without one. */
function LaneHead({ lane, laneId, run }: { lane: Lane; laneId: string; run: Run }) {
  const t = useTranslations("gate");
  const open = lane.barrier === "open";
  return (
    <div className="panel-head">
      <h2>{t("atGate")}</h2>
      <span className="row-tools">
        <span className={`tag ${open ? "ok" : "warn"}`}>
          {open ? t("barrierOpen") : t("barrierClosed")}
        </span>
        <DoneButton lane={lane} laneId={laneId} run={run} />
        {lane.state !== "IDLE" && <ResetButton laneId={laneId} run={run} />}
      </span>
    </div>
  );
}

/** The vehicle at the lane: the steps, where it stands, a HOLD to answer, its details, the crew's face (with its on/off switch) and the form due now. */
export function LanePanel({ lane, laneId, face, run }: LanePanelProps) {
  const t = useTranslations("gate");
  const hold = lane.state === "HOLD" ? lane.hold : null;
  const bad = lane.state === "HOLD" || lane.state === "REJECTED";
  const { upFront, matched } = useFaceUpFront(lane);
  const shown = faceShown(lane) || matched || lane.crew !== null; // past the checklist straight to the barrier: still 3 s
  const act = useAct(run, laneId);
  // the APD box, per pass: the next vehicle starts unticked
  const [ticked, setTicked] = useState({ attempt: lane.attempt_id, on: false });
  const apd = ticked.on && ticked.attempt === lane.attempt_id;
  const onApd = (on: boolean) => {
    if (apdTickSent(lane.state, apd, on)) void run(() => edge.laneApd(laneId));
    setTicked({ attempt: lane.attempt_id, on });
  };
  return (
    <section className={`panel lane-panel ${dirClass(lane.direction)}${idleClass(lane)}`}>
      <LaneHead lane={lane} laneId={laneId} run={run} />
      <StepBar lane={lane} apd={apd} />
      <IdChecks lane={lane} />
      <p className={`lane-state${bad ? " bad" : ""}`} role="status">
        {t(`state.${stateKey(lane)}`)}
      </p>
      {hold && <HoldBox lane={lane} hold={hold} laneId={laneId} run={run} />}
      <SopExtras lane={lane} act={act} />
      {lane.inside && <InsideBox inside={lane.inside} laneId={laneId} run={run} />}
      <GateNotices lane={lane} />
      <div className={bodyClass(shown, upFront)}>
        <div className="lane-info">
          <CameraRow lane={lane} laneId={laneId} />
          {lane.state !== "IDLE" && <Details lane={lane} />}
          <LaneForm lane={lane} laneId={laneId} run={run} act={act} apd={apd} onApd={onApd} />
        </div>
        <FaceSlot lane={lane} face={face} upFront={upFront} matched={matched} />
      </div>
    </section>
  );
}
