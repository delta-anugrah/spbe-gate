import type { z } from "zod";

/** Free text typed into a form never holds these: the cloud refuses them (teks-tidak-aman), so the gate must not store them. */
export const UNSAFE = /[<>"'&`]/;
const CONTROL = /\p{Cc}/u; // the cloud refuses control characters in any text too

/** `s` that also refuses UNSAFE characters; `parse` turns this reason into a 422 UNSAFE_TEXT. */
export function safeText(s: z.ZodString): z.ZodType<string> {
  return s.refine((text) => !UNSAFE.test(text), "UNSAFE_TEXT");
}

/** safeText without control characters: text that goes up to the cloud (documents, staff names). */
export function cloudText(s: z.ZodString): z.ZodType<string> {
  return safeText(s).refine((text) => !CONTROL.test(text), "UNSAFE_TEXT");
}
