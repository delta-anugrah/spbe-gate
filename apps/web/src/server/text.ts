import type { z } from "zod";

/** Free text typed into a form never holds these: the cloud refuses them (teks-tidak-aman), so the gate must not store them. */
export const UNSAFE = /[<>"'&`]/;

/** `s` that also refuses UNSAFE characters; `parse` turns this reason into a 422 UNSAFE_TEXT. */
export function safeText(s: z.ZodString): z.ZodType<string> {
  return s.refine((text) => !UNSAFE.test(text), "UNSAFE_TEXT");
}
