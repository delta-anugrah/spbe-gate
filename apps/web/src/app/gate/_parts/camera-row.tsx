"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { CameraSwitch, FaceView } from "@/components/face-camera";
import { EvidencePhoto, lanePhotoUrl } from "@/components/evidence-photo";
import { FaceMark } from "@/components/face-mark";
import { FaceTips } from "@/components/face-tips";
import { Picture } from "@/components/viewer";
import type { FaceCamera, Lane } from "@/lib/api";
import { API } from "@/lib/call";
import { laneRetry } from "@/lib/lane-retry";

import { FaceResult, FaceVerdict } from "./face-verdict";
import type { Run } from "./run";
import { cameraNeeded, cameraOffered, faceResult, unreadTagPlate } from "./steps";

/** The Gate page's face camera and its switches (gate-view's useFaceCamera). */
export type FaceControl = {
  camera: FaceCamera | null;
  toggle: () => Promise<void>;
  flip: () => void;
};

/** The crew's face camera, framed green once matched and red when not; no LIVE or lane chips (Abel 2026-12-08). */
export function GateFace({
  lane,
  face,
  matched,
}: {
  lane: Lane;
  face: FaceControl;
  matched: boolean;
}) {
  const { camera, toggle, flip } = face;
  let tone = "";
  if (lane.face) tone = lane.crew ? " ok" : " bad";
  return (
    <div className={`gate-face${tone}${matched ? " matched" : ""}`}>
      {!lane.crew && !matched && <FaceTips short />}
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
      <FaceResult lane={lane} />
    </div>
  );
}

// the lane's plate camera, not analysed: the Gate page's small preview
const lanePlatePreviewUrl = (lane: string) => `${API}/lanes/${encodeURIComponent(lane)}/plate.mjpg`;

/** "Lihat kamera" / "Tutup kamera": the choice counts for this pass only, and until its plate is known. */
function useLive(lane: Lane) {
  const [opened, setOpened] = useState<string | null>(null);
  const pass = lane.attempt_id ?? "idle";
  const needed = cameraNeeded(lane);
  const offered = !needed && cameraOffered(lane);
  const live = needed || (offered && opened === pass);
  return { live, offered, toggle: () => setOpened(live ? null : pass) };
}

function CameraToggle({ live, onClick }: { live: boolean; onClick: () => void }) {
  const t = useTranslations("gate");
  return (
    <button type="button" aria-expanded={live} onClick={onClick}>
      <ButtonIcon name={live ? "cameraOff" : "camera"} />
      {t(live ? "hideCamera" : "showCamera")}
    </button>
  );
}

function RereadPlate({ laneId, run }: { laneId: string; run: Run }) {
  const t = useTranslations("gate");
  const [reading, setReading] = useState(false);
  async function reread() {
    setReading(true);
    await run(() => laneRetry.plate(laneId)); // the edge reads for up to identify_s
    setReading(false);
  }
  return (
    <button type="button" disabled={reading} onClick={() => void reread()}>
      <ButtonIcon name="scan" />
      {reading ? t("rereading") : t("rereadPlate")}
    </button>
  );
}

/** The lane's plate camera, small, live only while the gate keeper must look at the truck or asked to (Abel 2026-12-25: not needed once the plate is known, and it held the line); "Baca plat lagi" while the plate is missing or the vehicle not known (Abel 2026-12-17), not while the tag's plate stands in (Abel 2026-12-22). */
function PlatePreview({ lane, laneId, run }: { lane: Lane; laneId: string; run: Run }) {
  const t = useTranslations("gate");
  const { live, offered, toggle } = useLive(lane);
  const canReread = lane.plate_reread && unreadTagPlate(lane) === null;
  const reading = lane.plate_reading && !lane.plate_by_tag;
  if (![live, offered, reading, canReread].some(Boolean)) return null;
  return (
    <figure className="plate-preview">
      {/* the stream covers the empty text once a frame comes; alt "" so a dead stream shows no broken-image icon (the figcaption names it) */}
      {live && (
        <>
          <div className="plate-frame">
            <span>{t("plateEmpty")}</span>
            <Picture src={lanePlatePreviewUrl(laneId)} alt="" />
          </div>
          <figcaption>{t("platePreview")}</figcaption>
        </>
      )}
      {offered && <CameraToggle live={live} onClick={toggle} />}
      {reading && (
        <p className="plate-reading" role="status">
          {t("plateReading")}
        </p>
      )}
      {canReread && <RereadPlate laneId={laneId} run={run} />}
    </figure>
  );
}

/** A failed face, small beside the plate camera, and "Scan ulang Face ID", which brings the face step up front again (Abel 2026-12-17). */
function FaceRetry({ lane, laneId, face, run }: CameraRowProps) {
  const t = useTranslations("gate");
  if (!lane.face_rescan) return null;
  return (
    <figure className="face-retry">
      <GateFace lane={lane} face={face} matched={false} />
      <figcaption>{t("faceCamera")}</figcaption>
      <button type="button" onClick={() => void run(() => laneRetry.face(laneId))}>
        <ButtonIcon name="face" />
        {t("rescanFace")}
      </button>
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
      {lane.plate !== null && lane.vehicle !== null && (
        <EvidencePhoto src={lanePhotoUrl(laneId, attempt, "plate")} caption={t("photoPlate")} />
      )}
      {lane.crew !== null && (
        <EvidencePhoto src={lanePhotoUrl(laneId, attempt, "face")} caption={t("photoFace")} />
      )}
    </>
  );
}

interface CameraRowProps {
  lane: Lane;
  laneId: string;
  face: FaceControl;
  run: Run;
}

/** The plate camera, a failed face and this pass's photos side by side, one row (Abel 2026-12-16). */
export function CameraRow({ lane, laneId, face, run }: CameraRowProps) {
  return (
    <div className="camera-row">
      <PlatePreview lane={lane} laneId={laneId} run={run} />
      <FaceRetry lane={lane} laneId={laneId} face={face} run={run} />
      <PassPhotos lane={lane} laneId={laneId} />
    </div>
  );
}
