import { describe, expect, it } from "vitest";
import { z } from "zod";

import { clearReason } from "./document-rules";
import { cancelIn, documentIn } from "./documents";
import { parse } from "./http";
import { staffIn } from "./staff-admin";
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

describe("lengths count code points, as the cloud's len() does (an emoji is one)", () => {
  const emoji = (n: number): string => "\u{1F600}".repeat(n);
  const invalid: unknown = expect.objectContaining({ reason: "INVALID_INPUT" });

  it("takes 500 emoji as a reason and refuses 501", () => {
    expect(parse(cancelIn, { reason: emoji(500) }).reason).toBe(emoji(500));
    expect(() => parse(cancelIn, { reason: emoji(501) })).toThrow(invalid);
  });

  it("takes a 50-emoji number and refuses 51", () => {
    const doc = { type: "LO", number: emoji(50), qty: 1, product: "LPG_3KG" };
    const times = {
      valid_from: "2026-12-16T00:00:00+07:00",
      valid_to: "2026-12-16T23:59:59+07:00",
    };
    expect(parse(documentIn, { ...doc, ...times }).number).toBe(emoji(50));
    expect(() => parse(documentIn, { ...doc, ...times, number: emoji(51) })).toThrow(invalid);
  });

  it("takes a 100-emoji staff name and refuses 101", () => {
    const pin = { pin: "123456", role: "GATE_KEEPER" };
    expect(parse(staffIn, { ...pin, name: emoji(100) }).name).toBe(emoji(100));
    expect(() => parse(staffIn, { ...pin, name: emoji(101) })).toThrow(invalid);
  });

  it("judges a reason's minimum of 2 by code points: one emoji is unclear", () => {
    for (const r of [emoji(1), "x", "aa"])
      // 1 code point (2 UTF-16 units), 1 letter, 1 repeated
      expect(() => clearReason(r)).toThrow(expect.objectContaining({ reason: "REASON_UNCLEAR" }));
    expect(clearReason("ok")).toBe("ok");
    expect(clearReason(`${emoji(1)}a`)).toBe(`${emoji(1)}a`);
  });
});
