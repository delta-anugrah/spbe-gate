import { vi } from "vitest";

import { type AudioLike, type VoiceSnapshot, VoicePlayer } from "./voice-player";

/** voice-player.test.ts's fakes: an audio element that only logs, and a player on a hand-moved clock. */
class FakeAudio implements AudioLike {
  currentTime = 0;
  preload = "";
  playbackRate = 1;
  preservesPitch = false;
  onended: (() => void) | null = null;
  onerror: (() => void) | null = null;
  paused = true;
  constructor(
    readonly src: string,
    private readonly log: string[],
    private readonly answer: () => Promise<void>,
  ) {}
  play(): Promise<void> {
    this.log.push(this.src);
    this.paused = false;
    return this.answer();
  }
  pause(): void {
    this.paused = true;
  }
  load(): void {}
  removeAttribute(): void {}
}

export const notAllowed = (): Error =>
  Object.assign(new Error("no gesture"), { name: "NotAllowedError" });

/** A player whose clips end only on `end()`; `gapMs` 0 plays the next clip at once. */
export function setup(gapMs = 0) {
  const played: string[] = [];
  const audios = new Map<string, FakeAudio>();
  const locks: boolean[] = [];
  let clock = 0;
  let answer: () => Promise<void> = () => Promise.resolve();
  const report = vi.fn();
  const player = new VoicePlayer({
    report,
    gapMs,
    createAudio: (src) => {
      const a = new FakeAudio(src, played, () => answer());
      audios.set(src, a);
      return a;
    },
    now: () => clock,
    onLocked: (l) => locks.push(l),
  });
  const end = (): void => {
    for (const a of audios.values()) if (a.onended) return a.onended();
  };
  return {
    player,
    audios,
    played,
    report,
    locks,
    end,
    tick: (ms: number) => (clock += ms),
    answerWith: (f: () => Promise<void>) => (answer = f),
  };
}

export const snap = (
  voice: [number, string][],
  extra: Partial<VoiceSnapshot> = {},
): VoiceSnapshot => ({
  lane: "IN-1",
  voice: voice.map(([seq, clip]) => ({ seq, clip })),
  ...extra,
});
/** The clips as events seq 1, 2, … */
export const seq1 = (...clips: string[]): [number, string][] => clips.map((c, i) => [i + 1, c]);
export const url = (clip: string): string => `/suara/${clip}.mp3`;
export const flush = (): Promise<void> => new Promise((r) => setTimeout(r, 0));
