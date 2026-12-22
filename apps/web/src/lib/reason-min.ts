/** Free text typed into a form never holds these (SEC-1), for text that stays at the gate; the edge's aman() refuses them too. */
export const UNSAFE = /[<>"'&`]/;

/** A typed reason needs 2 characters, as the edge and the cloud ask (Abel 2026-12-17). */
export const REASON_MIN = 2;

/** Long enough in code points (as the cloud's len()) and not one repeated character: "aa" fails. */
export function isClearReason(text: string): boolean {
  const r = text.trim();
  return [...r].length >= REASON_MIN && new Set(r.toLowerCase()).size > 1;
}
