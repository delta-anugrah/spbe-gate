/** A camera's live MJPEG preview (the edge's api/stream.py) read with fetch, so the page sees the stream end: an <img> fires no event when an MJPEG stream ends or is cut, and froze on its last frame. */

import { practicePlay, practising } from "./practice/switch";

const RETRY_MS = 2000; // a stream that ended, failed or stalled asks again after this
const STALL_MS = 10_000; // nothing received for this long: the connection is dead
const HEADER_MAX = 1024; // a part's headers are ~70 bytes; more without an end is not this stream
const HEADER_END = [...new TextEncoder().encode("\r\n\r\n")];
const LENGTH = /content-length:\s*(\d+)/i;

export type Show = (picture: Blob) => void;

type Fetch = (url: string, init: { signal: AbortSignal }) => Promise<Response>;

function indexOf(buf: Uint8Array, seq: number[]): number {
  for (let i = 0; i + seq.length <= buf.length; i++) {
    if (seq.every((b, j) => buf[i + j] === b)) return i;
  }
  return -1;
}

function joined(a: Uint8Array, b: Uint8Array): Uint8Array {
  const out = new Uint8Array(a.length + b.length);
  out.set(a);
  out.set(b, a.length);
  return out;
}

/** Shows each JPEG of a multipart body as it completes (every part carries its Content-Length); returns when the body ends. */
export async function readFrames(
  body: ReadableStream<Uint8Array>,
  show: Show,
  onData: () => void = () => {},
): Promise<void> {
  const reader = body.getReader();
  let buf: Uint8Array = new Uint8Array(0);
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    onData();
    buf = joined(buf, value);
    for (;;) {
      const end = indexOf(buf.subarray(0, HEADER_MAX), HEADER_END);
      if (end < 0) {
        if (buf.length >= HEADER_MAX) throw new Error("not an MJPEG part");
        break;
      }
      const size = LENGTH.exec(new TextDecoder().decode(buf.subarray(0, end)))?.[1];
      if (size === undefined) throw new Error("MJPEG part without Content-Length");
      const start = end + HEADER_END.length;
      if (buf.length < start + Number(size)) break;
      show(new Blob([buf.slice(start, start + Number(size))], { type: "image/jpeg" }));
      buf = buf.subarray(start + Number(size));
    }
  }
}

/** Shows `src` until the returned stop is called: each frame of a stream, or a still picture once. A stream that ends, fails or stalls is asked for again RETRY_MS later. */
export function play(
  src: string,
  show: Show,
  {
    fetch: get = fetch,
    retryMs = RETRY_MS,
    stallMs = STALL_MS,
  }: { fetch?: Fetch; retryMs?: number; stallMs?: number } = {},
): () => void {
  if (practising()) return practicePlay(src, show);
  let stopped = false;
  let ctl = new AbortController();
  let timer: ReturnType<typeof setTimeout> | undefined;
  const connect = async (): Promise<void> => {
    const mine = (ctl = new AbortController());
    let stall: ReturnType<typeof setTimeout> | undefined;
    const alive = () => {
      clearTimeout(stall);
      stall = setTimeout(() => mine.abort(), stallMs);
    };
    try {
      alive();
      const res = await get(src, { signal: mine.signal });
      if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);
      if (!res.headers.get("content-type")?.startsWith("multipart/")) {
        show(await res.blob());
        return; // a still picture: shown, nothing more to wait for
      }
      await readFrames(res.body, show, alive);
    } catch {
      // cut, refused or stalled: asked again below
    } finally {
      clearTimeout(stall);
    }
    if (!stopped) timer = setTimeout(() => void connect(), retryMs);
  };
  void connect();
  return () => {
    stopped = true;
    clearTimeout(timer);
    ctl.abort();
  };
}
