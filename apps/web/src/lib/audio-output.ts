import { ApiError, call, send } from "./call";
import type { VoiceClip } from "./voice-player";

/** Where the gate's voice clips play (Setelan Gate): the tablet, the mini PC's speaker or both. */
export const AUDIO_OUTPUTS = ["tablet", "gate", "both"] as const;
export type AudioOutput = (typeof AUDIO_OUTPUTS)[number];

export const audioOutput = {
  get: () => call<{ output: AudioOutput }>("/audio-output"),
  save: (output: AudioOutput) =>
    call<{ output: AudioOutput }>("/audio-output", send("PUT", { output })),
};

/** "Tes suara": call it straight from the click, or the browser blocks the tablet's sound. */
export async function testClip(output: AudioOutput, clip: VoiceClip): Promise<void> {
  const here =
    output !== "gate" &&
    new Audio(`/suara/${clip}.mp3`).play().catch(() => {
      throw new ApiError(0, "AUDIO_FAILED");
    });
  const there = output !== "tablet" && call<void>("/speaker/test", send("POST", { clip }));
  await Promise.all([here, there]);
}
