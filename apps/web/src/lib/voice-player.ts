/** The gate's voice clips (apps/web/public/suara): the only names a URL is ever built from. */
export const VOICE_CLIPS = [
  "rfid_valid",
  "rfid_tidak_valid",
  "plat_valid",
  "plat_tidak_terbaca",
  "plat_tidak_terdaftar",
  "dokumen_valid",
  "dokumen_tidak_valid",
  "wajah_valid",
  "wajah_tidak_terdaftar",
  "wajah_tidak_cocok",
  "gerbang_terbuka",
  "gerbang_tertutup",
  "apd_lengkap",
  "fasilitas_bongkar_siap",
] as const;
export type VoiceClip = (typeof VOICE_CLIPS)[number];

/** A plate spelled aloud at the gate in (voice_plate_spell): eja_a..eja_z, eja_0..eja_9, and the pause between its groups. */
export const SPELL_CLIPS = [
  ..."abcdefghijklmnopqrstuvwxyz0123456789".split("").map((c) => `eja_${c}`),
  "eja_jeda",
];

const ALL = [...VOICE_CLIPS, ...SPELL_CLIPS];
const KNOWN: ReadonlySet<string> = new Set(ALL);
const STALE_MS = 20_000; // a clip queued longer is no news any more (a fast visit queues ~9 clips)
const MAX_QUEUE = 24; // a spelled plate alone is up to 11 short clips
const MAX_CLIP_MS = 10_000; // a clip whose end never comes does not hold the queue

/** The part of HTMLAudioElement the player uses (a fake in the tests). */
export type AudioLike = {
  play(): Promise<void>;
  pause(): void;
  load(): void;
  removeAttribute(name: string): void;
  currentTime: number;
  preload: string;
  onended: ((ev: never) => unknown) | null; // never: the player sets them and reads no event
  onerror: ((ev: never) => unknown) | null;
};

/** The lane snapshot's voice fields: its last events (seq increasing per lane and edge process), the edge process's id, where they play (missing: tablet). */
export type LaneVoice = {
  voice?: VoiceEvent[];
  voice_epoch?: string;
  audio_output?: "tablet" | "gate" | "both";
};

export type VoiceSnapshot = LaneVoice & { lane: string };

function unhook(a: AudioLike): void {
  a.onended = null;
  a.onerror = null;
}

type VoiceEvent = { seq: number; clip: string };
const isEvent = (e: unknown): e is VoiceEvent =>
  e instanceof Object &&
  "seq" in e &&
  Number.isFinite(e.seq) &&
  "clip" in e &&
  typeof e.clip === "string";

const playsHere = (output = "tablet"): boolean => output === "tablet" || output === "both";

type Deps = {
  createAudio: (src: string) => AudioLike;
  now: () => number;
  onLocked: (locked: boolean) => void;
  report: (error: unknown) => void; // a clip that failed for another reason than autoplay, once per player
};

/** Plays each lane voice event once, one clip at a time; events already there when a lane is first seen never play. */
export class VoicePlayer {
  private readonly audio = new Map<string, AudioLike>();
  private lane: string | null = null;
  private lastSeq = -Infinity;
  private epoch: string | undefined;
  private readonly oldEpochs = new Set<string>();
  private queue: { clip: string; at: number }[] = [];
  private current: AudioLike | null = null;
  private playToken = 0; // only the newest play attempt's handlers act
  private watchdog: ReturnType<typeof setTimeout> | null = null;
  private locked = false;
  private warned = false;
  private disposed = false;

  constructor(private readonly deps: Deps) {
    for (const clip of ALL) {
      const a = deps.createAudio(`/suara/${clip}.mp3`);
      a.preload = "auto";
      this.audio.set(clip, a);
    }
  }

  /** A lane snapshot from the poll or an action; null (a failed poll) changes nothing. */
  feed(snapshot: VoiceSnapshot | null): void {
    if (!snapshot || this.disposed) return;
    // the edge's JSON: anything odd is no event, never a thrown error in the gate page
    const list: unknown[] = Array.isArray(snapshot.voice) ? snapshot.voice : [];
    const events = list.filter(isEvent);
    const top = Math.max(-Infinity, ...events.map((e) => e.seq));
    const epoch = typeof snapshot.voice_epoch === "string" ? snapshot.voice_epoch : undefined;
    if (snapshot.lane !== this.lane) {
      this.lane = snapshot.lane;
      this.lastSeq = top;
      this.epoch = epoch;
      this.oldEpochs.clear();
      this.queue = [];
      return;
    }
    if (!this.followEpoch(epoch)) return;
    // seq never goes back here: a late, older answer must not make its events new again
    const fresh = events.filter((e) => e.seq > this.lastSeq).sort((a, b) => a.seq - b.seq);
    this.lastSeq = Math.max(this.lastSeq, top);
    if (playsHere(snapshot.audio_output)) this.enqueue(fresh.map((e) => e.clip));
    else {
      // the gate speaker plays them now: no waiting clip, no "Aktifkan suara" button
      this.queue = [];
      this.setLocked(false);
    }
  }

  /** False for a late answer from before the edge restarted; a restart (new epoch) makes its whole list new. */
  private followEpoch(epoch: string | undefined): boolean {
    if (epoch === undefined || epoch === this.epoch) return true; // missing: unchanged
    if (this.oldEpochs.has(epoch)) return false;
    if (this.epoch !== undefined) {
      this.oldEpochs.add(this.epoch);
      this.lastSeq = -Infinity; // seq starts over on the new edge process
    }
    this.epoch = epoch;
    return true;
  }

  private enqueue(clips: string[]): void {
    for (const clip of clips) if (KNOWN.has(clip)) this.queue.push({ clip, at: this.deps.now() });
    if (this.queue.length > MAX_QUEUE) this.queue.splice(0, this.queue.length - MAX_QUEUE);
    this.next();
  }

  /** The tap on "Aktifkan suara": the queue goes on. */
  unlock(): void {
    this.setLocked(false);
    this.next();
  }

  dispose(): void {
    this.disposed = true;
    this.queue = [];
    this.stopWatchdog();
    for (const a of this.audio.values()) {
      unhook(a);
      a.pause();
      a.removeAttribute("src");
      a.load();
    }
    this.audio.clear();
    this.current = null;
  }

  private next(): void {
    if (this.current || this.locked || this.disposed) return;
    let item = this.queue.shift();
    while (item && this.deps.now() - item.at > STALE_MS) item = this.queue.shift();
    if (!item) return;
    const head = item;
    const a = this.audio.get(head.clip);
    if (!a) return;
    this.current = a;
    const token = ++this.playToken;
    a.currentTime = 0;
    a.onended = () => this.done(token);
    a.onerror = () => this.done(token);
    this.watchdog = setTimeout(() => this.done(token), MAX_CLIP_MS);
    a.play().catch((e: unknown) => {
      // an AbortError from an earlier, paused play of this same element must not cut this one
      if (token !== this.playToken || !this.current) return;
      if (e instanceof Object && "name" in e && e.name === "NotAllowedError") {
        this.queue.unshift(head);
        unhook(a);
        this.current = null;
        this.stopWatchdog();
        this.setLocked(true);
        return;
      }
      if (!this.warned) this.deps.report(e);
      this.warned = true;
      this.done(token);
    });
  }

  private done(token: number): void {
    const a = this.current;
    if (token !== this.playToken || !a) return;
    unhook(a);
    a.pause(); // the watchdog's case: no two clips at once
    this.current = null;
    this.stopWatchdog();
    this.next();
  }

  private stopWatchdog(): void {
    if (this.watchdog) clearTimeout(this.watchdog);
    this.watchdog = null;
  }

  private setLocked(locked: boolean): void {
    if (this.locked === locked) return;
    this.locked = locked;
    this.deps.onLocked(locked);
  }
}
