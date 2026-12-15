// This device's own camera in the browser (getUserMedia): open it, take frames for the edge, and name why it would not open.

export type Facing = "user" | "environment"; // front (selfie) or back camera

const IDEAL = { width: 1280, height: 720 };
const MAX_WIDTH = 960; // the frames sent to the edge: enough for the face checks, light on the Wi-Fi
const JPEG_QUALITY = 0.8;
const KEY = "spbe.camera."; // + lane: this device's camera side while it is on

const PROBLEMS: Record<string, string> = {
  NotAllowedError: "CAMERA_DENIED",
  SecurityError: "CAMERA_DENIED",
  NotFoundError: "CAMERA_NOT_FOUND",
  OverconstrainedError: "CAMERA_NOT_FOUND",
  NotReadableError: "CAMERA_BUSY", // another app holds it
  AbortError: "CAMERA_BUSY",
};

/** Why the browser would not open the camera, as a reason code. */
export function cameraProblem(error: unknown): string {
  const name = typeof error === "object" && error !== null && "name" in error ? error.name : "";
  return PROBLEMS[String(name)] ?? "CAMERA_FAILED";
}

/** The camera, or why not: a page over plain http (not localhost) gets no camera at all. */
export async function openCamera(facing: Facing): Promise<MediaStream | string> {
  if (!window.isSecureContext || !("mediaDevices" in navigator)) return "CAMERA_NEEDS_HTTPS";
  const video = { facingMode: { ideal: facing }, ...IDEAL };
  return navigator.mediaDevices.getUserMedia({ video, audio: false }).catch(cameraProblem);
}

/** A frame of the playing video as JPEG, at most MAX_WIDTH wide; null until the video shows. */
export function snapshot(video: HTMLVideoElement, canvas: HTMLCanvasElement): Promise<Blob | null> {
  if (!video.videoWidth) return Promise.resolve(null);
  const scale = Math.min(1, MAX_WIDTH / video.videoWidth);
  canvas.width = Math.round(video.videoWidth * scale);
  canvas.height = Math.round(video.videoHeight * scale);
  canvas.getContext("2d")?.drawImage(video, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve) => {
    canvas.toBlob(resolve, "image/jpeg", JPEG_QUALITY);
  });
}

/** Turns the camera off (its light too) and empties the video. */
export function stopCamera(video: HTMLVideoElement): void {
  const stream = video.srcObject;
  if (stream instanceof MediaStream) stream.getTracks().forEach((track) => track.stop());
  video.srcObject = null;
}

/** This device's camera side for the lane while it is on, kept across reloads; null: off. */
export function savedFacing(lane: string): Facing | null {
  const side = localStorage.getItem(KEY + lane);
  return side === "user" || side === "environment" ? side : null;
}

export function saveFacing(lane: string, facing: Facing | null): void {
  if (facing) localStorage.setItem(KEY + lane, facing);
  else localStorage.removeItem(KEY + lane);
}
