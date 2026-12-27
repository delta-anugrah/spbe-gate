import { clipUrl } from "./clip-url";
import { type AudioLike, GAP_MS, NORMAL_SPEED } from "./voice-player";

const SPELLABLE = /^[A-Z0-9]$/;

/** The plate's clips, grouped as the gate spells it (edge lane_in._spelled): one per character A-Z and 0-9, eja_jeda between groups, anything else skipped. */
export function spellPlate(plate: string): string[] {
  const clips: string[] = [];
  for (const group of plate.toUpperCase().split(/\s+/)) {
    const chars = [...group].filter((c) => SPELLABLE.test(c)).map((c) => `eja_${c.toLowerCase()}`);
    if (chars.length > 0 && clips.length > 0) clips.push("eja_jeda");
    clips.push(...chars);
  }
  return clips;
}

type Deps = {
  createAudio: (src: string) => AudioLike;
  onPlaying: (plate: string | null) => void;
  gapMs?: number; // the tests' 0
};

/** "Bacakan": one plate spelled aloud on this tablet's speaker at a time; a second press stops the first. */
export class PlateSpeaker {
  private token = 0;
  private audio: AudioLike | null = null;
  private gap: ReturnType<typeof setTimeout> | null = null;
  private playing: string | null = null;

  constructor(private readonly deps: Deps) {}

  /** Call it straight from the click, or the browser blocks the sound. The plate already playing only stops. */
  press(plate: string, speed: number): void {
    const again = this.playing === plate;
    this.stop();
    if (again) return;
    const clips = spellPlate(plate);
    if (clips.length === 0) return;
    this.set(plate);
    this.play(++this.token, clips, speed / NORMAL_SPEED);
  }

  stop(): void {
    this.token++;
    if (this.gap) clearTimeout(this.gap);
    this.gap = null;
    if (this.audio) {
      this.audio.onended = null;
      this.audio.onerror = null;
      this.audio.pause();
    }
    this.audio = null;
    this.set(null);
  }

  private play(token: number, clips: string[], rate: number): void {
    const [clip, ...rest] = clips;
    if (token !== this.token) return;
    if (clip === undefined) return this.stop();
    const a = this.deps.createAudio(clipUrl(clip));
    this.audio = a;
    a.preservesPitch = true; // slower, not deeper
    a.playbackRate = rate;
    const next = () => {
      if (token !== this.token) return;
      this.audio = null;
      const gapMs = this.deps.gapMs ?? GAP_MS;
      if (gapMs === 0 || rest.length === 0) return this.play(token, rest, rate);
      this.gap = setTimeout(() => {
        this.gap = null;
        this.play(token, rest, rate);
      }, gapMs);
    };
    a.onended = next;
    a.onerror = next; // a missing clip skips its character, never hangs the plate
    a.play().catch(() => {
      if (token === this.token) this.stop();
    });
  }

  private set(plate: string | null): void {
    if (this.playing === plate) return;
    this.playing = plate;
    this.deps.onPlaying(plate);
  }
}
