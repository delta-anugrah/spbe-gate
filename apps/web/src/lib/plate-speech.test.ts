import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { PlateSpeaker, spellPlate } from "./plate-speech";
import { SPELL_CLIPS } from "./voice-player";
import type { AudioLike } from "./voice-player";

// the edge's own test (test_voice.py) reads the same cases: the tablet and the gate spell a plate alike
const FIXTURE = join(import.meta.dirname, "../../../../edge/tests/fixtures/eja-plat.json");
const CASES = (
  JSON.parse(readFileSync(FIXTURE, "utf8")) as { cases: { plate: string; clips: string[] }[] }
).cases;

describe("spellPlate", () => {
  it.each(CASES)("spells $plate as the gate does", ({ plate, clips }) => {
    expect(spellPlate(plate)).toEqual(clips);
  });

  it("uses only the existing clips", () => {
    expect(
      spellPlate("ABCDEFGHIJKLM NOPQRSTUVWXYZ 0123456789").every((c) => SPELL_CLIPS.includes(c)),
    ).toBe(true);
  });
});

function setup() {
  const audios: (AudioLike & { src: string; paused: boolean })[] = [];
  const states: (string | null)[] = [];
  const speaker = new PlateSpeaker({
    gapMs: 0,
    onPlaying: (p) => states.push(p),
    createAudio: (src) => {
      const a = {
        src,
        paused: true,
        currentTime: 0,
        preload: "",
        playbackRate: 1,
        preservesPitch: false,
        onended: null,
        onerror: null,
        play() {
          a.paused = false;
          return Promise.resolve();
        },
        pause() {
          a.paused = true;
        },
        load() {},
        removeAttribute() {},
      } as AudioLike & { src: string; paused: boolean };
      audios.push(a);
      return a;
    },
  });
  const end = () => audios.at(-1)?.onended?.(undefined as never);
  return { speaker, audios, states, end, played: () => audios.map((a) => a.src) };
}

describe("PlateSpeaker", () => {
  it("plays the plate's clips one after another at the set speed, then is idle", () => {
    const s = setup();
    s.speaker.press("B 12", 75);
    s.end();
    s.end();
    s.end();
    expect(s.played()).toEqual([
      "/suara/eja_b.mp3",
      "/suara/eja_jeda.mp3",
      "/suara/eja_1.mp3",
      "/suara/eja_2.mp3",
    ]);
    expect(s.audios.every((a) => a.playbackRate === 0.75 && a.preservesPitch)).toBe(true);
    s.end();
    expect(s.states).toEqual(["B 12", null]);
  });

  it("stops the plate playing on a second press of it", () => {
    const s = setup();
    s.speaker.press("B 12", 100);
    s.speaker.press("B 12", 100);
    expect(s.audios[0]?.paused).toBe(true);
    s.end();
    expect(s.played()).toEqual(["/suara/eja_b.mp3"]);
    expect(s.states).toEqual(["B 12", null]);
  });

  it("stops the first plate when another one is pressed", () => {
    const s = setup();
    s.speaker.press("B 12", 100);
    s.speaker.press("D 9", 100);
    s.audios[0]?.onended?.(undefined as never); // the stopped plate's late end plays nothing
    expect(s.played()).toEqual(["/suara/eja_b.mp3", "/suara/eja_d.mp3"]);
    expect(s.states).toEqual(["B 12", null, "D 9"]);
  });
});
