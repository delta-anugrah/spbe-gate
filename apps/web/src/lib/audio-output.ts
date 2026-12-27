import { clipUrl } from "./clip-url";
import { ApiError, call, send } from "./call";
import { NORMAL_SPEED, type VoiceClip, type VoiceSpeed } from "./voice-player";

/** Where the gate's voice clips play (Setelan Gate): the tablet, the mini PC's speaker or both. */
export const AUDIO_OUTPUTS = ["tablet", "gate", "both"] as const;
export type AudioOutput = (typeof AUDIO_OUTPUTS)[number];
/** Setelan Gate's audio panel: where the clips play, and how fast on the tablet. */
export type AudioSettings = { output: AudioOutput; speed: VoiceSpeed };

export const audioOutput = {
  get: () => call<AudioSettings>("/audio-output"),
  save: (settings: AudioSettings) => call<AudioSettings>("/audio-output", send("PUT", settings)),
};

/** "Tes suara": call it straight from the click, or the browser blocks the tablet's sound. The speed is the tablet's only: aplay plays at 1x. */
export async function testClip({ output, speed }: AudioSettings, clip: VoiceClip): Promise<void> {
  const audio = output !== "gate" && new Audio(clipUrl(clip));
  if (audio) {
    audio.preservesPitch = true;
    audio.playbackRate = speed / NORMAL_SPEED;
  }
  const here =
    audio &&
    audio.play().catch(() => {
      throw new ApiError(0, "AUDIO_FAILED");
    });
  const there = output !== "tablet" && call<void>("/speaker/test", send("POST", { clip }));
  await Promise.all([here, there]);
}
