"use client";

import { useTranslations } from "next-intl";
import { type ReactNode, useEffect, useState } from "react";

import { Viewer } from "@/components/viewer";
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
    <button className={camera.on ? undefined : "primary"} onClick={onClick} disabled={disabled}>
      {camera.on ? t("turnOff") : t("turnOn")}
    </button>
  );
}

/** The live preview, the edge drawing the face box and what to fix over it. */
export function FaceView({
  camera,
  big = false,
  children,
}: {
  camera: FaceCamera | null;
  big?: boolean;
  children?: ReactNode;
}) {
  const t = useTranslations("camera");
  return (
    <Viewer
      src={camera?.on ? facePreviewUrl(camera.lane) : null}
      label={camera ? t("lane", { lane: camera.lane }) : null}
      empty={camera ? t("off") : t("missing")}
      big={big}
    >
      {children}
    </Viewer>
  );
}
