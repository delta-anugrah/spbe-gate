"use client";

import { useTranslations } from "next-intl";
import { type ReactNode, useEffect, useState } from "react";

import { CameraIcon, Viewer } from "@/components/viewer";
import { edge, type FaceCamera, facePreviewUrl } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

/** The lane's face camera and its on/off switch. Off is switched on the edge itself: the webcam closes at once, whatever else reads it. onNotice must be stable (a state setter). */
export function useFaceCamera(onNotice: (text: string | null) => void) {
  const [camera, setCamera] = useState<FaceCamera | null>(null);
  const { errorText } = useReasonText();

  useEffect(() => {
    edge
      .faceCameras()
      .then((list) => setCamera(list[0] ?? null))
      .catch((e: unknown) => onNotice(errorText(e)));
  }, [onNotice, errorText]);

  async function toggle() {
    if (!camera) return;
    onNotice(null);
    try {
      setCamera(await edge.setFaceCamera(camera.lane, !camera.on));
    } catch (e) {
      onNotice(errorText(e));
    }
  }

  return { camera, toggle };
}

export function CameraSwitch({
  camera,
  onClick,
  disabled = false,
}: {
  camera: FaceCamera | null;
  onClick: () => void;
  disabled?: boolean;
}) {
  const t = useTranslations("camera");
  if (!camera) return null;
  return (
    <button
      className={camera.on ? "cam-switch" : "cam-switch primary"}
      onClick={onClick}
      disabled={disabled}
    >
      <CameraIcon off={camera.on} />
      {camera.on ? t("turnOff") : t("turnOn")}
    </button>
  );
}

/** The live preview, the edge drawing the face box and what to fix over it. */
export function FaceView({
  camera,
  big = false,
  bare = false,
  action,
  children,
}: {
  camera: FaceCamera | null;
  big?: boolean;
  bare?: boolean; // no LIVE and lane chips
  action?: ReactNode;
  children?: ReactNode;
}) {
  const t = useTranslations("camera");
  return (
    <Viewer
      src={camera?.on ? facePreviewUrl(camera.lane) : null}
      label={camera && !bare ? t("lane", { lane: camera.lane }) : null}
      live={!bare}
      empty={camera ? t("off") : t("missing")}
      big={big}
      action={action}
    >
      {children}
    </Viewer>
  );
}
