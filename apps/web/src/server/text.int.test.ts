import { describe, expect, it } from "vitest";
import { z } from "zod";

import { cancelIn, documentIn } from "./documents";
import { parse } from "./http";
import { cloudText } from "./text";

const cloud = cloudText(z.string());
const REASON = "Surat Jalan Ma'ruf & Co hilang di jalan";
const lineSeps = [0x2028, 0x2029].map((c) => `a${String.fromCharCode(c)}b`);

describe("cloudText: the cloud's rule (teks-tidak-aman)", () => {
  it("allows apostrophes, quotes, & and backticks: real names hold them", () => {
    for (const text of ["Ujang Ma'ruf & Co", 'D"Angelo', "Sa`id", "Budi \u{1F600}"])
      expect(parse(cloud, text)).toBe(text);
  });

  it("refuses < >, control characters, U+2028, U+2029 and lone surrogates", () => {
    for (const text of ["A<b>", "a > b", "a\tb", "a\u007fb", "a\u009fb", ...lineSeps, "a\udc00b"])
      expect(() => parse(cloud, text)).toThrow(expect.objectContaining({ reason: "UNSAFE_TEXT" }));
  });

  it("takes a document and a cancel reason with an apostrophe", () => {
    const doc = {
      type: "LO",
      number: "LO/2026/12/0001",
      qty: 560,
      product: "LPG_3KG",
      valid_from: "2026-12-16T00:00:00+07:00",
      valid_to: "2026-12-16T23:59:59+07:00",
      reason: REASON,
    };
    expect(parse(documentIn, doc).reason).toBe(REASON);
    expect(parse(cancelIn, { reason: REASON }).reason).toBe(REASON);
  });
});
