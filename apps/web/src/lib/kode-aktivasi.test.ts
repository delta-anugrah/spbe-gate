import { describe, expect, it } from "vitest";

import { fitWithin, rapikanKode } from "./kode-aktivasi";

describe("rapikanKode", () => {
  it("tidies a typed code", () => {
    expect(rapikanKode("abcd efgh-ijkl")).toBe("ABCD-EFGH-IJKL");
    expect(rapikanKode("  7k2m9qxd4trv ")).toBe("7K2M-9QXD-4TRV");
  });

  it("takes the code out of a link", () => {
    expect(rapikanKode("https://x/aktivasi?kode=ABCD-EFGH-IJKL")).toBe("ABCD-EFGH-IJKL");
    expect(rapikanKode("https://x/aktivasi?a=1&kode=abcdefghijkl#top")).toBe("ABCD-EFGH-IJKL");
  });

  it("gives null unless the text holds exactly 12 letters and digits", () => {
    expect(rapikanKode("ABC")).toBeNull();
    expect(rapikanKode("ABCD-EFGH-IJKL-MNOP")).toBeNull();
    expect(rapikanKode("ABCD-EFGH-IJK!")).toBeNull();
    expect(rapikanKode("")).toBeNull();
    expect(rapikanKode("https://x/aktivasi?kode=%E0%A4%A")).toBeNull();
  });
});

describe("fitWithin", () => {
  it("keeps a small picture as it is", () => {
    expect(fitWithin(800, 600, 1280)).toEqual({ width: 800, height: 600 });
  });

  it("shrinks the longer side to the limit and keeps the shape", () => {
    expect(fitWithin(4000, 3000, 1280)).toEqual({ width: 1280, height: 960 });
    expect(fitWithin(3000, 4000, 1280)).toEqual({ width: 960, height: 1280 });
  });
});
