/** The tablet's link to the site PC, timed with small pings of its own: the health poll also waits for the edge and agen-lokasi, so a slow one is no proof of a weak WiFi. */
export type Link = "good" | "slow" | "lost";

export const FIRST_PING_MS = 1_000; // the page itself loads first, and one only passed through asks nothing
export const PING_EVERY_MS = 5_000; // after the last answer, never two at once
export const SLOW_MS = 3_000; // a good link answers in milliseconds; pc-spbe-01's weak one took up to 6.6 s (2026-12-29)
export const LOST_MS = 10_000;
const REFUSED_LIMIT = 2; // one refused ping is a blip

/** Pings until stopped (the returned function) and tells each change of the link, "good" first left unsaid. */
export function watchLink(
  ping: (signal: AbortSignal) => Promise<void>,
  tell: (link: Link) => void,
): () => void {
  let link: Link = "good";
  let refused = 0;
  let stopped = false;
  let abort = new AbortController();
  const now = (is: Link): void => {
    if (stopped || is === link) return;
    link = is;
    tell(is);
  };
  const ask = async (): Promise<void> => {
    abort = new AbortController();
    let late = false;
    const slow = setTimeout(() => {
      late = true;
      if (link === "good") now("slow"); // a lost link stays lost until an answer
    }, SLOW_MS);
    const lost = setTimeout(() => {
      now("lost");
      abort.abort();
    }, LOST_MS);
    try {
      await ping(abort.signal);
      refused = 0;
      now(late ? "slow" : "good");
    } catch {
      refused += 1;
      if (refused >= REFUSED_LIMIT) now("lost");
    }
    clearTimeout(slow);
    clearTimeout(lost);
    if (!stopped) next = setTimeout(() => void ask(), PING_EVERY_MS);
  };
  let next = setTimeout(() => void ask(), FIRST_PING_MS);
  return () => {
    stopped = true;
    clearTimeout(next);
    abort.abort();
  };
}
