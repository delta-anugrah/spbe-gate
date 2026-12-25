"use client";

import { useTranslations } from "next-intl";
import { type CSSProperties, type ReactNode, useEffect, useMemo, useState } from "react";

import { FaceMark } from "@/components/face-mark";
import { useBrowserCamera } from "@/components/use-browser-camera";
import { CameraIcon, Viewer } from "@/components/viewer";
import { edge, type FaceCamera, facePreviewUrl } from "@/lib/api";
import { type Facing, saveFacing, savedFacing } from "@/lib/browser-camera";
import { type FaceSeen, faceSeen, mirrored } from "@/lib/face-seen";
import { PERCENT } from "@/lib/load";
import { useReasonText } from "@/lib/reasons";
import { usePoll } from "@/lib/use-poll";
import type { NoticeText } from "@/components/notice";

import { ButtonIcon } from "./button-icon";

/** A lane camera as this device has it: the tablet's own camera (driver tablet) is on while this device sends it, on the side it last used. */
function onThisDevice(camera: FaceCamera, facing: Facing | null): FaceCamera {
  if (!camera.tablet) return camera;
  return { ...camera, on: facing !== null, facing: facing ?? camera.facing ?? "user" };
}

/** The lane's face camera and its switches. The edge's own camera (webcam, gate camera) is switched on the edge: it closes at once, whatever else reads it. The tablet's own camera is switched on this device, and the choice is kept across reloads. onNotice must be stable (a state setter). */
export function useFaceCamera(onNotice: (text: NoticeText) => void) {
  const [camera, setCamera] = useState<FaceCamera | null>(null);
  const { errorNotice } = useReasonText();

  useEffect(() => {
    edge
      .faceCameras()
      .then((list) => {
        const first = list.at(0);
        setCamera(first ? onThisDevice(first, savedFacing(first.lane)) : null);
      })
      .catch((e: unknown) => onNotice(errorNotice(e)));
  }, [onNotice, errorNotice]);

  /** This device's own camera on a side, or off (null). */
  function setSide(facing: Facing | null) {
    if (!camera) return;
    saveFacing(camera.lane, facing);
    setCamera(onThisDevice(camera, facing));
  }

  async function toggle() {
    if (!camera) return;
    onNotice(null);
    if (camera.tablet) {
      setSide(camera.on ? null : (camera.facing ?? "user"));
      return;
    }
    try {
      setCamera(await edge.setFaceCamera(camera.lane, !camera.on));
    } catch (e) {
      onNotice(errorNotice(e));
    }
  }

  const flip = () => setSide(camera?.facing === "user" ? "environment" : "user");
  return { camera, toggle, flip };
}

/** On/off, and for the tablet's own camera front/back. */
export function CameraSwitch({
  camera,
  onClick,
  onFlip,
  disabled = false,
}: {
  camera: FaceCamera | null;
  onClick: () => void;
  onFlip?: () => void;
  disabled?: boolean;
}) {
  const t = useTranslations("camera");
  if (!camera) return null;
  return (
    <span className="camera-buttons">
      {camera.tablet && camera.on && onFlip && (
        <button className="cam-switch" onClick={onFlip} disabled={disabled}>
          <ButtonIcon name="swap" />
          {t("flip")}
        </button>
      )}
      <button
        className={camera.on ? "cam-switch" : "cam-switch primary"}
        onClick={onClick}
        disabled={disabled}
      >
        <CameraIcon off={camera.on} />
        {camera.on ? t("turnOff") : t("turnOn")}
      </button>
    </span>
  );
}

const SEEN_POLL_MS = 250;
const LOW_FACE = 0.7; // a box ending below this share of the frame has its tag above it
const pct = (share: number) => `${share * PERCENT}%`;

/** Corner marks around the face and what to fix, as sharp text: fitted to the picture by .face-frame from its ratio (letterboxed, or cropped where the viewer covers, as on the Gate page). */
function FaceBox({ seen, mirror }: { seen: FaceSeen; mirror: boolean }) {
  const t = useTranslations("camera");
  const { reason } = useReasonText();
  if (!seen.box) return null;
  const [x, y, w, h] = mirror ? mirrored(seen.box) : seen.box;
  return (
    <div className="face-frame" style={{ "--ratio": seen.ratio } as CSSProperties}>
      <div
        className={`face-box ${seen.ok ? "ok" : "warn"}`}
        style={{ left: pct(x), top: pct(y), width: pct(w), height: pct(h) }}
      >
        <span className={y + h > LOW_FACE ? "face-tag above" : "face-tag"}>
          {seen.ok ? t("ready") : reason(seen.reason ?? "")}
        </span>
      </div>
    </div>
  );
}

interface Checked {
  checking?: boolean; // a scan line runs across the picture
  result?: "ok" | "bad" | null; // flashes once: unmounted while checking, so each new one flashes again
}

/** The check's result to flash: none while it is the one already there when the camera came on (an old one), only one from a new check. */
function useFreshResult(result: "ok" | "bad" | null, checking: boolean) {
  const [stale, setStale] = useState(result);
  if (stale !== null && (checking || !result)) setStale(null);
  return stale === null ? result : null;
}

/** Over the picture: the face the edge sees, the scan while checking, the outcome, and why the camera does not work. */
function FaceMarks({
  seen,
  mirror = false,
  problem = null,
  checking,
  result,
}: Checked & { seen: FaceSeen | null; mirror?: boolean; problem?: string | null }) {
  const fresh = useFreshResult(result ?? null, checking === true);
  return (
    <>
      {seen && <FaceBox seen={seen} mirror={mirror} />}
      {checking && <span className="face-scan" aria-hidden="true" />}
      {fresh && <FaceMark result={fresh} flash />}
      {problem && (
        <span className="glass bad face-problem" role="status">
          {problem}
        </span>
      )}
    </>
  );
}

/** The face in the edge's preview, polled. */
function EdgeMarks({ lane, ...checked }: Checked & { lane: string }) {
  const load = useMemo(() => () => faceSeen(lane), [lane]);
  const [seen] = usePoll(load, SEEN_POLL_MS);
  return <FaceMarks seen={seen} {...checked} />;
}

type FaceViewProps = Checked & {
  camera: FaceCamera | null;
  big?: boolean;
  bare?: boolean; // no LIVE and lane chips
  action?: ReactNode; // in the picture's top right corner (the camera switch)
  children?: ReactNode;
};

/** The edge's own camera (a webcam, a gate camera): its MJPEG preview. */
function EdgeFaceView(props: FaceViewProps) {
  const { camera, big = false, bare = false, action, checking, result, children } = props;
  const t = useTranslations("camera");
  return (
    <Viewer
      src={camera?.on ? facePreviewUrl(camera.lane) : null}
      label={camera && !bare ? t("lane", { lane: camera.lane }) : null}
      live={!bare}
      empty={camera ? t("off") : t("missing")}
      big={big}
      marks={camera?.on && <EdgeMarks lane={camera.lane} checking={checking} result={result} />}
      action={action}
    >
      {children}
    </Viewer>
  );
}

/** This device's own camera: its video at once, mirrored on the front side like a phone's, with the face the edge sees in the frames it sends. */
function DeviceFaceView(props: FaceViewProps & { camera: FaceCamera }) {
  const { camera, big = false, bare = false, action, checking, result, children } = props;
  const t = useTranslations("camera");
  const { reason } = useReasonText();
  const facing = camera.facing ?? "user";
  const lane = camera.on ? camera.lane : null;
  const { videoRef, seen, problem } = useBrowserCamera(lane, facing, true);
  const mirror = facing === "user";
  const marks = { seen, mirror, problem: problem && reason(problem), checking, result };
  return (
    <Viewer
      media={camera.on && <video ref={videoRef} className={mirror ? "mirror" : ""} playsInline />}
      src={null}
      label={bare ? null : t("lane", { lane: camera.lane })}
      live={!bare}
      empty={t("deviceOff")}
      big={big}
      marks={camera.on && <FaceMarks {...marks} />}
      action={action}
    >
      {children}
    </Viewer>
  );
}

/** The live camera with the face drawn over it by the tablet, sharp at any size; while checking a scan line runs across it, then the outcome flashes. */
export function FaceView(props: FaceViewProps) {
  const { camera } = props;
  if (camera?.tablet) return <DeviceFaceView {...props} camera={camera} />;
  return <EdgeFaceView {...props} />;
}
