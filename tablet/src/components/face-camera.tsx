"use client";

import { type ReactNode, useEffect, useState } from "react";

import { Viewer } from "@/components/viewer";
import { edge, type FaceCamera, facePreviewUrl } from "@/lib/api";
import { errorText } from "@/lib/messages";

/** The lane's face camera and its on/off switch. Off is switched on the edge itself: the webcam
    closes at once, whatever else reads it. onNotice must be stable (a state setter). */
export function useFaceCamera(onNotice: (text: string | null) => void) {
  const [camera, setCamera] = useState<FaceCamera | null>(null);

  useEffect(() => {
    edge
      .faceCameras()
      .then((list) => setCamera(list[0] ?? null))
      .catch((e: unknown) => onNotice(errorText(e)));
  }, [onNotice]);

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
  if (!camera) return null;
  return (
    <button className={camera.on ? undefined : "primary"} onClick={onClick} disabled={disabled}>
      {camera.on ? "Matikan kamera" : "Nyalakan kamera"}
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
  return (
    <Viewer
      src={camera?.on ? facePreviewUrl(camera.lane) : null}
      label={camera ? `Lane ${camera.lane}` : null}
      empty={camera ? "Kamera dimatikan" : "Kamera wajah tidak ditemukan"}
      big={big}
    >
      {children}
    </Viewer>
  );
}
