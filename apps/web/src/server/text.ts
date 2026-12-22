import type { z } from "zod";

import { UNSAFE } from "../lib/reason-min";

/** What the cloud refuses in any text it stores (teks-tidak-aman): < >, control characters, U+2028 (Zl), U+2029 (Zp), lone surrogates. */
export const CLOUD_UNSAFE = /[<>\p{Cc}\p{Zl}\p{Zp}\p{Cs}]/u;

/** `s` that also refuses UNSAFE characters; `parse` turns this reason into a 422 UNSAFE_TEXT. */
export function safeText(s: z.ZodString): z.ZodType<string> {
  return s.refine((text) => !UNSAFE.test(text), "UNSAFE_TEXT");
}

/** Text that goes up to the cloud (documents, staff names), judged by the cloud's own rule: names like Ma'ruf pass. */
export function cloudText(s: z.ZodString): z.ZodType<string> {
  return s.refine((text) => !CLOUD_UNSAFE.test(text), "UNSAFE_TEXT");
}
