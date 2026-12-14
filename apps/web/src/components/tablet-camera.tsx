"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { CameraIcon } from "@/components/viewer";
import { edge } from "@/lib/api";

const FRAME_MS = 250; // 4 frames a second: enough for the face check, light on the LAN
const FRAME_WIDTH = 640;
const JPEG_QUALITY = 0.8;

type Problem = "tabletInsecure" | "tabletDenied" | "tabletMissing" | "tabletFailed";

function problemOf(e: unknown): Problem {
  if (!window.isSecureContext) return "tabletInsecure"; // plain http: Chrome hides the camera
  const name = e instanceof DOMException ? e.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") return "tabletDenied";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "tabletMissing";
  return "tabletFailed";
}

/** One JPEG of the video, at most FRAME_WIDTH wide, posted to the lane; false when there was nothing to send. */
function sendFrame(
  video: HTMLVideoElement,
  canvas: HTMLCanvasElement,
  lane: string,
  done: () => void,
) {
  if (video.videoWidth === 0 || document.hidden) return false;
  canvas.width = Math.min(FRAME_WIDTH, video.videoWidth);
  canvas.height = Math.round((video.videoHeight * canvas.width) / video.videoWidth);
  canvas.getContext("2d")?.drawImage(video, 0, 0, canvas.width, canvas.height);
  canvas.toBlob(
    (jpeg) => {
      if (!jpeg) return done();
      // a lost frame is only a lost frame: the face check reads the next one
      edge
        .faceFrame(lane, jpeg)
        .catch(() => undefined)
        .finally(done);
    },
    "image/jpeg",
    JPEG_QUALITY,
  );
  return true;
}

/** The tablet's front camera as the lane's face camera: shown here, and sent to the edge a few frames a second while on screen. */
export function TabletVideo({ lane }: { lane: string }) {
  const t = useTranslations("camera");
  const ref = useRef<HTMLVideoElement>(null);
  const [problem, setProblem] = useState<Problem | null>(null);

  useEffect(() => {
    let stream: MediaStream | null = null;
    let stopped = false;
    let busy = false;
    let timer = 0;
    const canvas = document.createElement("canvas");
    const tick = () => {
      if (busy || !ref.current) return;
      busy = sendFrame(ref.current, canvas, lane, () => (busy = false));
    };
    const constraints = { video: { facingMode: "user", width: { ideal: 1280 } }, audio: false };
    // in a promise: without a secure page mediaDevices is missing, and that lands in catch too
    Promise.resolve()
      .then(() => navigator.mediaDevices.getUserMedia(constraints))
      .then((s) => {
        stream = s;
        if (stopped) return s.getTracks().forEach((track) => track.stop());
        if (ref.current) ref.current.srcObject = s;
        timer = window.setInterval(tick, FRAME_MS);
      })
      .catch((e: unknown) => setProblem(problemOf(e)));
    return () => {
      stopped = true;
      window.clearInterval(timer);
      stream?.getTracks().forEach((track) => track.stop());
    };
  }, [lane]);

  if (problem)
    return (
      <div className="empty" role="alert">
        <CameraIcon off />
        {t(problem)}
      </div>
    );
  return <video ref={ref} className="mirror" autoPlay playsInline muted />;
}
