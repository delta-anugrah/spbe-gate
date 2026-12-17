import { afterEach, describe, expect, it, vi } from "vitest";

import { AUDIO_OUTPUTS, testClip } from "./audio-output";

afterEach(() => vi.unstubAllGlobals());

describe("Tes suara", () => {
  it("plays on the tablet, sends to the gate speaker, or both, as the chosen output says", async () => {
    const played: string[] = [];
    const posted: unknown[] = [];
    vi.stubGlobal(
      "Audio",
      class {
        constructor(private readonly src: string) {}
        play() {
          played.push(this.src);
          return Promise.resolve();
        }
      },
    );
    vi.stubGlobal("fetch", (url: string, init: RequestInit) => {
      posted.push([url, init.body]);
      return Promise.resolve(new Response(null, { status: 204 }));
    });
    const seen = [];
    for (const output of AUDIO_OUTPUTS) {
      played.length = posted.length = 0;
      await testClip(output, "rfid_valid");
      seen.push([output, played.length, posted.length]);
    }

    expect(seen).toEqual([
      ["tablet", 1, 0],
      ["gate", 0, 1],
      ["both", 1, 1],
    ]);
    expect(posted).toEqual([["/api/speaker/test", '{"clip":"rfid_valid"}']]);
  });
});
