"use client";

import { useTranslations } from "next-intl";

import { FaceMark } from "@/components/face-mark";
import { useBrowserCamera } from "@/components/use-browser-camera";
import { Picture } from "@/components/viewer";
import { type FaceCamera, facePreviewUrl } from "@/lib/api";
import { type CaptureProgress, guideShare, turnsDone } from "@/lib/face-guide";
import { PERCENT } from "@/lib/load";
import { useReasonText } from "@/lib/reasons";

const TICKS = 60;
const FULL_TURN_DEG = 360;

interface FaceGuideProps {
  camera: FaceCamera | null;
  progress: CaptureProgress | null; // the capture running on the camera's lane
  ready: number | null; // photos of a face taken, waiting for the crew to be saved
  scanning: boolean; // a capture is running: the crew must see it is being scanned
}

/** The ring around the face: TICKS ticks, the first `share` of them lit. */
function Ticks({ share }: { share: number }) {
  const lit = Math.round(share * TICKS);
  return (
    <svg viewBox="0 0 200 200" aria-hidden="true">
      {Array.from({ length: TICKS }, (_, i) => (
        <line
          key={i}
          x1="100"
          y1="3"
          x2="100"
          y2="13"
          transform={`rotate(${(i * FULL_TURN_DEG) / TICKS} 100 100)`}
          className={i < lit ? "on" : undefined}
        />
      ))}
    </svg>
  );
}

/** This device's own camera in the hole: its frames go to the edge for the guided capture, which looks at them itself (no face box). */
function DeviceHole({ camera }: { camera: FaceCamera }) {
  const t = useTranslations("camera");
  const { reason } = useReasonText();
  const facing = camera.facing ?? "user";
  const { videoRef, problem } = useBrowserCamera(camera.on ? camera.lane : null, facing, false);
  if (!camera.on) return <span>{t("deviceOff")}</span>;
  return (
    <>
      <video ref={videoRef} className={facing === "user" ? "mirror" : ""} playsInline />
      {problem && <span className="glass bad face-problem">{reason(problem)}</span>}
    </>
  );
}

/** The crew's own face, round and mirrored like a phone's front camera. */
function Hole({ camera, scanning }: { camera: FaceCamera | null; scanning: boolean }) {
  const t = useTranslations("camera");
  let view = <span>{camera ? t("off") : t("missing")}</span>;
  if (camera?.tablet) view = <DeviceHole camera={camera} />;
  else if (camera?.on)
    view = (
      <Picture src={facePreviewUrl(camera.lane, true)} alt={t("lane", { lane: camera.lane })} />
    );
  return (
    <div className="face-hole">
      {view}
      {scanning && <span className="face-scan" aria-hidden="true" />}
    </div>
  );
}

/** What the crew should do now, and why the last frame did not count. */
function Say({ progress, ready, scanning }: Omit<FaceGuideProps, "camera">) {
  const t = useTranslations("register");
  const { reason } = useReasonText();
  let say = t("guide.idle");
  if (progress) say = t(`guide.${progress.step}`);
  else if (ready !== null) say = t("faceReadyChip");
  return (
    <p className="face-say" aria-live="polite">
      {scanning && <em className="face-scanning">{t("scanning")}</em>}
      <strong>{say}</strong>
      {progress?.hint && <span>{reason(progress.hint)}</span>}
    </p>
  );
}

/** The crew's own view while their face is taken, like a phone's face ID: their face in a circle, a ring of ticks that fills with the frontal photos and each head turn, an arrow for the turn asked, and what to do now. */
export function FaceGuide({ camera, progress, ready, scanning }: FaceGuideProps) {
  const t = useTranslations("register");
  const share = guideShare(progress, ready !== null);
  const turn = progress?.step === "FRONT" ? null : progress?.step;
  const turned = progress ? turnsDone(progress) : 0;
  return (
    <div className="face-guide">
      <div
        className="face-ring"
        role="progressbar"
        aria-label={t("guide.progress")}
        aria-valuemin={0}
        aria-valuemax={PERCENT}
        aria-valuenow={Math.round(share * PERCENT)}
      >
        <Ticks share={share} />
        <Hole camera={camera} scanning={scanning} />
        {/* a head turn that counted flashes, the face done stays; keyed: each new turn flashes again */}
        {ready !== null ? (
          <FaceMark result="ok" />
        ) : (
          turned > 0 && <FaceMark key={turned} result="ok" flash />
        )}
        {turn && <span className={`face-turn ${turn.toLowerCase()}`} aria-hidden="true" />}
      </div>
      <Say progress={progress} ready={ready} scanning={scanning} />
    </div>
  );
}
