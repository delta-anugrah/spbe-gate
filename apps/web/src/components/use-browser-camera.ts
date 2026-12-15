"use client";

import { useEffect, useRef, useState } from "react";

import { ApiError } from "@/lib/api";
import { type Facing, openCamera, snapshot, stopCamera } from "@/lib/browser-camera";
import { type FaceSeen, pushFrame } from "@/lib/face-seen";

const MIN_GAP_MS = 150; // at most ~6 frames a second to the edge
const RETRY_MS = 1000; // after a refused frame: another device holds the lane, or the edge is down

let pageDevice: string | null = null;
// one id per page load: the edge holds the lane for it, so flipping or reopening the camera keeps the lane
const deviceId = () => (pageDevice ??= crypto.randomUUID());

interface Job {
  lane: string;
  facing: Facing;
  withSeen: boolean; // ask the edge for the face in each frame
}

interface Report {
  seen: (seen: FaceSeen | null) => void;
  problem: (reason: string | null) => void;
}

const pause = (ms: number) =>
  new Promise<void>((resolve) => {
    setTimeout(resolve, ms);
  });

/** One frame to the edge; how long to wait before the next. */
async function send(job: Job & { device: string }, frame: Blob, report: Report) {
  try {
    report.seen((await pushFrame(job.lane, job.device, frame, job.withSeen)) ?? null);
    report.problem(null);
    return MIN_GAP_MS;
  } catch (e) {
    report.problem(e instanceof ApiError ? e.reason : "PROCESS_DOWN");
    return RETRY_MS;
  }
}

/** Opens the camera into the video, then sends its frames one after the other until live.on goes false. */
async function stream(
  job: Job,
  video: HTMLVideoElement,
  live: { on: boolean },
  report: Report,
): Promise<void> {
  const camera = await openCamera(job.facing);
  if (typeof camera === "string") {
    report.problem(camera);
    return;
  }
  if (!live.on) {
    camera.getTracks().forEach((track) => track.stop()); // turned off while the camera opened
    return;
  }
  report.problem(null); // a problem of the camera's last opening is over
  video.muted = true;
  video.srcObject = camera;
  await video.play().catch(() => undefined);
  const sender = { ...job, device: deviceId() };
  const canvas = document.createElement("canvas");
  while (live.on) {
    const started = performance.now();
    // a hidden page's video may freeze: never hand the edge an old picture as live
    const frame = document.hidden ? null : await snapshot(video, canvas);
    const wait = frame ? await send(sender, frame, report) : MIN_GAP_MS;
    await pause(Math.max(0, wait - (performance.now() - started)));
  }
}

/** This device's own camera as the lane's face camera (lane null: off): the video to show, the face the edge sees in it (withSeen) and why it does not work, as a reason code. */
export function useBrowserCamera(lane: string | null, facing: Facing, withSeen: boolean) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [seen, setSeen] = useState<FaceSeen | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    const video = videoRef.current;
    if (!lane || !video) return;
    const live = { on: true };
    // an answer that comes after the camera stopped (flipped, switched off) is dropped
    const report: Report = {
      seen: (value) => live.on && setSeen(value),
      problem: (reason) => live.on && setProblem(reason),
    };
    void stream({ lane, facing, withSeen }, video, live, report);
    return () => {
      live.on = false;
      stopCamera(video);
    };
  }, [lane, facing, withSeen]);
  return { videoRef, seen, problem };
}
