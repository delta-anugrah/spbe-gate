"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { reportThrown } from "@/platform/report-client";

import { type VoiceSnapshot, VoicePlayer } from "./voice-player";

/** Plays the lane's voice events on this tablet; `locked` while the browser waits for a tap to allow sound. */
export function useGateVoice(lane: VoiceSnapshot | null): { locked: boolean; unlock: () => void } {
  const player = useRef<VoicePlayer | null>(null);
  const [locked, setLocked] = useState(false);

  useEffect(() => {
    const p = new VoicePlayer({
      createAudio: (src) => new Audio(src),
      now: Date.now,
      onLocked: setLocked,
      report: reportThrown,
    });
    player.current = p;
    return () => {
      p.dispose();
      player.current = null;
    };
  }, []);

  // after the effect above, so a new player (StrictMode's second mount) sees the snapshot as its first
  useEffect(() => player.current?.feed(lane), [lane]);

  const unlock = useCallback(() => player.current?.unlock(), []);
  return { locked, unlock };
}
