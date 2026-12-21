import { describe, expect, it, vi } from "vitest";

import { play, readFrames } from "./mjpeg";

const MULTIPART = { "content-type": "multipart/x-mixed-replace; boundary=frame" };
const bytes = (s: string) => new TextEncoder().encode(s);
const part = (jpeg: string) =>
  bytes(`--frame\r\nContent-Type: image/jpeg\r\nContent-Length: ${jpeg.length}\r\n\r\n${jpeg}\r\n`);
const joined = (...chunks: Uint8Array[]) => new Uint8Array(chunks.flatMap((c) => [...c]));
const text = (b: Blob) => b.text();

/** A body that sends these chunks, then ends (or, open, stays silent until aborted). */
function body(
  chunks: Uint8Array[],
  open = false,
  signal?: AbortSignal,
): ReadableStream<Uint8Array> {
  return new ReadableStream({
    start(c) {
      chunks.forEach((chunk) => c.enqueue(chunk));
      if (!open) c.close();
      signal?.addEventListener("abort", () => c.error(new Error("aborted")));
    },
  });
}

/** The edge answering one frame, then ending the stream. */
const stream = () => Promise.resolve(new Response(body([part("frame")]), { headers: MULTIPART }));

describe("an MJPEG body", () => {
  it("gives each frame whole and in order, however the chunks fall", async () => {
    const all = joined(part("first"), part("second\r\n--frame"), part("3"));
    const seen: Blob[] = [];

    await readFrames(body([all.slice(0, 7), all.slice(7, 60), all.slice(60)]), (b) => seen.push(b));

    expect(await Promise.all(seen.map(text))).toEqual(["first", "second\r\n--frame", "3"]);
    expect(seen[0]?.type).toBe("image/jpeg");
  });

  it("refuses a part without its length", async () => {
    const bad = bytes("--frame\r\nContent-Type: image/jpeg\r\n\r\nxx\r\n");
    await expect(readFrames(body([bad]), () => {})).rejects.toThrow();
  });
});

describe("a live picture", () => {
  it("connects again once the stream ended (an <img> froze on its last frame)", async () => {
    const get = vi.fn(stream);
    const show = vi.fn();

    const stop = play("/live.mjpg", show, { fetch: get, retryMs: 5 });
    await vi.waitFor(() => expect(get.mock.calls.length).toBeGreaterThanOrEqual(3));
    stop();

    expect(show).toHaveBeenCalled();
  });

  it("connects again when the stream stays open but sends nothing", async () => {
    const get = vi.fn((_url: string, { signal }: { signal: AbortSignal }) =>
      Promise.resolve(new Response(body([part("frame")], true, signal), { headers: MULTIPART })),
    );

    const stop = play("/live.mjpg", vi.fn(), { fetch: get, retryMs: 5, stallMs: 20 });
    await vi.waitFor(() => expect(get.mock.calls.length).toBeGreaterThanOrEqual(2));
    stop();
  });

  it("connects again after a refusal, shows a still picture once, and stops when told", async () => {
    const answers = [new Response(null, { status: 502 }), new Response("jpeg")];
    const get = vi.fn(() => Promise.resolve(answers.shift() ?? new Response("again")));
    const show = vi.fn();

    const stop = play("/capture.jpg", show, { fetch: get, retryMs: 5 });
    await vi.waitFor(() => expect(show).toHaveBeenCalledTimes(1));
    await new Promise((r) => setTimeout(r, 30));
    stop();

    expect(get).toHaveBeenCalledTimes(2);
  });

  it("asks nothing more once stopped", async () => {
    const get = vi.fn(stream);

    play("/live.mjpg", vi.fn(), { fetch: get, retryMs: 5 })();
    await new Promise((r) => setTimeout(r, 30));

    expect(get).toHaveBeenCalledTimes(1);
  });
});
