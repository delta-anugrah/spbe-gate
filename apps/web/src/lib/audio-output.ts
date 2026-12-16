import { call, send } from "./call";

/** Where the gate's voice clips play (Setelan Gate): the tablet, the mini PC's speaker or both. */
export const AUDIO_OUTPUTS = ["tablet", "gate", "both"] as const;
export type AudioOutput = (typeof AUDIO_OUTPUTS)[number];

export const audioOutput = {
  get: () => call<{ output: AudioOutput }>("/audio-output"),
  save: (output: AudioOutput) =>
    call<{ output: AudioOutput }>("/audio-output", send("PUT", { output })),
};
