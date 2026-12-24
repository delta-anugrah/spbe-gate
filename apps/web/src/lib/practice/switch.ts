/** Belajar's practice page works the real screens on made-up data: while it is open no call leaves the browser. */

/** The practice page; the address alone decides, so nothing can switch practice on over a real screen. */
export const PRACTICE_PATH = "/belajar/latihan";

/** What answers in place of the edge: each API call, and the picture of a camera. */
export interface Practice {
  answer: (path: string, init: RequestInit) => Promise<unknown>;
  picture: (src: string) => string; // an SVG document
}

const PICTURE_MS = 300;
export const PRACTICE_POLL_MS = 250; // the screens follow the lesson at once, not after a second

let practice: Practice | null = null;

export const practising = (): boolean =>
  typeof window !== "undefined" && window.location.pathname === PRACTICE_PATH;

/** Set by the practice page before its screen mounts; null when it leaves. */
export function setPractice(next: Practice | null): void {
  practice = next;
}

/** A call made while practising: answered here or refused, never sent on. */
export async function practiceCall<T>(path: string, init: RequestInit): Promise<T> {
  if (!practice) throw new Error(`no practice answer for ${path}`);
  return (await practice.answer(path, init)) as T;
}

/** A camera's address on the practice page: its drawing, for a plain <img>. */
export const practiceImage = (src: string): string =>
  `data:image/svg+xml,${encodeURIComponent(practice?.picture(src) ?? "")}`;

/** lib/mjpeg's play() on the practice page: the camera's drawing, shown again whenever it changes. */
export function practicePlay(src: string, show: (picture: Blob) => void): () => void {
  let last = "";
  const look = (): void => {
    const next = practice?.picture(src) ?? "";
    if (next === last) return;
    last = next;
    show(new Blob([next], { type: "image/svg+xml" }));
  };
  look();
  const id = setInterval(look, PICTURE_MS);
  return () => clearInterval(id);
}
