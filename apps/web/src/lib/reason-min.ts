/** Every typed reason (a HOLD's decision, a cancelled visit, a gate document, a BAST without a
 * photo): 2 characters or more, as the edge, its documents table and the cloud ask (Abel 2026-12-17). */
export const REASON_MIN = 2;

/** Long enough in code points (as the cloud's len(); an emoji is one) and not one character
 * repeated: "ok" passes, "aa" does not. */
export function isClearReason(text: string): boolean {
  const r = text.trim();
  return [...r].length >= REASON_MIN && new Set(r.toLowerCase()).size > 1;
}
