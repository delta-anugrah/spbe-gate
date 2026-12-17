import { describe, expect, it, vi } from "vitest";

import { type AudioLike, type VoiceSnapshot, VoicePlayer } from "./voice-player";

class FakeAudio implements AudioLike {
  currentTime = 0;
  preload = "";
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

const notAllowed = (): Error => Object.assign(new Error("no gesture"), { name: "NotAllowedError" });

function setup() {
  const played: string[] = [];
  const audios = new Map<string, FakeAudio>();
  const locks: boolean[] = [];
  let clock = 0;
  let answer: () => Promise<void> = () => Promise.resolve();
  const report = vi.fn();
  const player = new VoicePlayer({
    report,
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
    played,
    report,
    locks,
    end,
    tick: (ms: number) => (clock += ms),
    answerWith: (f: () => Promise<void>) => (answer = f),
  };
}

const snap = (voice: [number, string][], extra: Partial<VoiceSnapshot> = {}): VoiceSnapshot => ({
  lane: "IN-1",
  voice: voice.map(([seq, clip]) => ({ seq, clip })),
  ...extra,
});
/** The clips as events seq 1, 2, … */
const seq1 = (...clips: string[]): [number, string][] => clips.map((c, i) => [i + 1, c]);
const url = (clip: string): string => `/suara/${clip}.mp3`;
const flush = (): Promise<void> => new Promise((r) => setTimeout(r, 0));

describe("VoicePlayer", () => {
  it("plays nothing already there on the first snapshot", () => {
    const s = setup();
    s.player.feed(snap(seq1("rfid_valid", "plat_valid")));
    expect(s.played).toEqual([]);
  });

  it("plays new events once, in seq order, one at a time", () => {
    const s = setup();
    s.player.feed(snap(seq1("rfid_valid")));
    s.player.feed(
      snap([
        [1, "rfid_valid"],
        [3, "dokumen_valid"],
        [2, "plat_valid"],
      ]),
    );
    expect(s.played).toEqual([url("plat_valid")]);
    s.end();
    expect(s.played).toEqual([url("plat_valid"), url("dokumen_valid")]);
    s.end();
    s.player.feed(snap(seq1("rfid_valid", "plat_valid", "dokumen_valid")));
    s.player.feed(snap(seq1("rfid_valid", "plat_valid", "dokumen_valid")));
    expect(s.played).toHaveLength(2);
  });

  it("starts from nothing when the first snapshot has no events", () => {
    const s = setup();
    s.player.feed(snap([]));
    s.player.feed(snap(seq1("wajah_valid")));
    expect(s.played).toEqual([url("wajah_valid")]);
  });

  it("ignores a null snapshot and an older answer arriving late", () => {
    const s = setup();
    s.player.feed(snap(seq1("rfid_valid")));
    s.player.feed(snap(seq1("rfid_valid", "plat_valid")));
    s.end();
    s.player.feed(null);
    s.player.feed(snap(seq1("rfid_valid")));
    s.player.feed(snap(seq1("rfid_valid", "plat_valid")));
    expect(s.played).toEqual([url("plat_valid")]);
  });

  it("an older answer in the same epoch never replays", () => {
    const s = setup();
    const a = { voice_epoch: "a" };
    s.player.feed(snap(seq1("rfid_valid"), a));
    s.player.feed(snap(seq1("rfid_valid", "plat_valid"), a));
    s.end();
    s.player.feed(snap(seq1("rfid_valid"), a));
    s.player.feed(snap(seq1("rfid_valid", "plat_valid"), a));
    expect(s.played).toEqual([url("plat_valid")]);
  });

  it("plays the new list after the edge restarted, but the first snapshot stays silent", () => {
    const s = setup();
    const a = { voice_epoch: "a" };
    const b = { voice_epoch: "b" };
    s.player.feed(snap(seq1("rfid_valid", "plat_valid"), a));
    s.player.feed(snap([[2, "plat_valid"]])); // no epoch: unchanged
    expect(s.played).toEqual([]);
    s.player.feed(snap(seq1("wajah_valid"), b));
    expect(s.played).toEqual([url("wajah_valid")]);
    s.end();
    s.player.feed(snap(seq1("wajah_valid"), b));
    // a late answer from before the restart replays nothing
    s.player.feed(snap(seq1("rfid_valid", "plat_valid", "dokumen_valid"), a));
    expect(s.played).toEqual([url("wajah_valid")]);
  });

  it("marks a switched-to lane's events played", () => {
    const s = setup();
    s.player.feed(snap(seq1("rfid_valid")));
    s.player.feed(snap([[7, "gerbang_terbuka"]], { lane: "OUT-1" }));
    s.player.feed(snap(seq1("rfid_valid")));
    expect(s.played).toEqual([]);
    s.player.feed(snap(seq1("rfid_valid", "gerbang_tertutup")));
    expect(s.played).toEqual([url("gerbang_tertutup")]);
  });

  it("plays nothing when the output is the gate speaker, and does not replay later", () => {
    const s = setup();
    s.player.feed(snap([], { audio_output: "gate" }));
    s.player.feed(snap(seq1("rfid_valid"), { audio_output: "gate" }));
    s.player.feed(snap(seq1("rfid_valid"), { audio_output: "both" }));
    expect(s.played).toEqual([]);
    s.player.feed(snap(seq1("rfid_valid", "plat_valid"), { audio_output: "both" }));
    expect(s.played).toEqual([url("plat_valid")]);
  });

  it("drops the lock and the waiting clips when the output moves to the gate", async () => {
    const s = setup();
    s.answerWith(() => Promise.reject(notAllowed()));
    s.player.feed(snap([]));
    s.player.feed(snap(seq1("rfid_valid")));
    await flush();
    expect(s.locks).toEqual([true]);
    s.player.feed(snap(seq1("rfid_valid"), { audio_output: "gate" }));
    expect(s.locks).toEqual([true, false]);
    s.answerWith(() => Promise.resolve());
    s.player.feed(snap(seq1("rfid_valid", "plat_valid"), { audio_output: "both" }));
    expect(s.played).toEqual([url("rfid_valid"), url("plat_valid")]);
  });

  it("plays the APD and facility clips", () => {
    const s = setup();
    s.player.feed(snap([]));
    s.player.feed(snap(seq1("apd_lengkap", "fasilitas_bongkar_siap")));
    s.end();
    expect(s.played).toEqual([url("apd_lengkap"), url("fasilitas_bongkar_siap")]);
  });

  it("never builds a URL from an unknown clip", () => {
    const s = setup();
    s.player.feed(snap([]));
    s.player.feed(snap(seq1("../../etc/passwd", "https://x.test/a")));
    expect(s.played).toEqual([]);
  });

  it("drops clips queued over 20 s and caps the queue at 24", () => {
    const s = setup();
    s.player.feed(snap([]));
    s.player.feed(snap(seq1("rfid_valid")));
    s.player.feed(snap(seq1("rfid_valid", "plat_valid")));
    s.tick(21_000);
    s.end();
    expect(s.played).toEqual([url("rfid_valid")]);
    const many = Array.from({ length: 30 }, (_, i): [number, string] => [10 + i, "wajah_valid"]);
    s.player.feed(snap(many));
    for (let i = 0; i < 30; i++) s.end();
    expect(s.played).toHaveLength(1 + 24);
  });

  it("spells a plate in order, a repeated character too, then the clips after it", () => {
    const s = setup();
    s.player.feed(snap([]));
    const plate = ["eja_b", "eja_jeda", "eja_1", "eja_1", "eja_jeda", "eja_k"];
    s.player.feed(snap(seq1(...plate, "rfid_valid", "plat_valid")));
    for (let i = 0; i < 8; i++) s.end();
    expect(s.played).toEqual([...plate, "rfid_valid", "plat_valid"].map(url));
  });

  it("still plays a clip queued 14 s", () => {
    const s = setup();
    s.player.feed(snap([]));
    s.player.feed(snap(seq1("rfid_valid", "plat_valid")));
    s.tick(19_000);
    s.end();
    expect(s.played).toEqual([url("rfid_valid"), url("plat_valid")]);
  });

  it("locks on NotAllowedError, then one unlock plays the waiting clip", async () => {
    const s = setup();
    s.answerWith(() => Promise.reject(notAllowed()));
    s.player.feed(snap([]));
    s.player.feed(snap(seq1("rfid_valid")));
    await flush();
    expect(s.locks).toEqual([true]);
    s.answerWith(() => Promise.resolve());
    s.player.unlock();
    expect(s.locks).toEqual([true, false]);
    expect(s.played).toEqual([url("rfid_valid"), url("rfid_valid")]);
  });

  it("skips a clip that fails another way, warning once", async () => {
    const s = setup();
    s.answerWith(() => Promise.reject(new Error("decode")));
    s.player.feed(snap([]));
    s.player.feed(snap(seq1("rfid_valid", "plat_valid")));
    await flush();
    await flush();
    expect(s.played).toEqual([url("rfid_valid"), url("plat_valid")]);
    expect(s.report).toHaveBeenCalledTimes(1);
    expect(s.locks).toEqual([]);
  });

  it("treats a malformed voice field as no events", () => {
    const s = setup();
    s.player.feed(snap([]));
    const odd = { lane: "IN-1", voice: [null, { seq: "2", clip: "plat_valid" }, 5] };
    s.player.feed(odd as unknown as VoiceSnapshot);
    s.player.feed({ lane: "IN-1", voice: "x" } as unknown as VoiceSnapshot);
    expect(s.played).toEqual([]);
  });

  it("moves on when a clip never ends", () => {
    vi.useFakeTimers();
    try {
      const s = setup();
      s.player.feed(snap([]));
      s.player.feed(snap(seq1("rfid_valid", "plat_valid")));
      vi.advanceTimersByTime(10_000);
      expect(s.played).toEqual([url("rfid_valid"), url("plat_valid")]);
    } finally {
      vi.useRealTimers();
    }
  });

  it("an earlier play's late AbortError does not cut the next clip on the same element", async () => {
    vi.useFakeTimers();
    try {
      const s = setup();
      let abortFirst: (e: Error) => void = () => {};
      s.answerWith(() => new Promise((_, reject) => (abortFirst = reject)));
      s.player.feed(snap([]));
      s.player.feed(snap(seq1("rfid_valid")));
      s.answerWith(() => Promise.resolve());
      s.player.feed(snap(seq1("rfid_valid", "rfid_valid")));
      vi.advanceTimersByTime(10_000); // the first never started: watchdog, then the same clip again
      expect(s.played).toEqual([url("rfid_valid"), url("rfid_valid")]);
      abortFirst(Object.assign(new Error("paused"), { name: "AbortError" }));
      await vi.advanceTimersByTimeAsync(0);
      s.player.feed(snap(seq1("rfid_valid", "rfid_valid", "plat_valid")));
      expect(s.played).toHaveLength(2); // the second rfid_valid still plays
      expect(s.report).not.toHaveBeenCalled();
      s.end();
      expect(s.played).toEqual([url("rfid_valid"), url("rfid_valid"), url("plat_valid")]);
    } finally {
      vi.useRealTimers();
    }
  });

  it("does nothing after dispose", () => {
    const s = setup();
    s.player.feed(snap([]));
    s.player.dispose();
    s.player.feed(snap(seq1("rfid_valid")));
    expect(s.played).toEqual([]);
  });
});
