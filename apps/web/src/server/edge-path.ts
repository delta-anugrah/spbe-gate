// The one judge of a request path (MAINT-10): authorize checks, and the /api forwarder sends, the same decoded segments.

// a segment holding one of these, once decoded, moves the path when it is rebuilt: %2e%2e becomes .., %2f a new segment
const MOVES = /[/\\\0]/;

/** The decoded segments as they are, or null when one is "." or ".." or holds "/", "\" or NUL. */
export function safeSegments(segments: readonly string[]): string[] | null {
  const moves = segments.some((s) => s === "." || s === ".." || MOVES.test(s));
  return moves ? null : [...segments];
}

const VERSION = "/api/v1/";

/** The raw path without the public version: /api/v1/x is /api/x inside. Only this exact spelling; any other keeps its v1 and matches no rule. */
export function unversioned(pathname: string): string {
  return pathname.startsWith(VERSION) ? `/api/${pathname.slice(VERSION.length)}` : pathname;
}

/** The path decoded segment by segment, or null when it is badly encoded or a segment is not safe (safeSegments). */
export function decodedPath(pathname: string): string | null {
  let parts: string[];
  try {
    parts = pathname.split("/").map(decodeURIComponent);
  } catch {
    return null; // a lone % or a broken UTF-8 sequence
  }
  return safeSegments(parts.slice(1)) === null ? null : parts.join("/");
}
