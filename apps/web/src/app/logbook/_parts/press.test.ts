import { describe, expect, it } from "vitest";

import id from "../../../../messages/id.json";
import { isPress, pressText, type Say } from "./press";

// the logbook's Indonesian text, with {name} filled in as next-intl does for plain values
const say: Say = (key, values = {}) => {
  const found = key
    .split(".")
    .reduce<unknown>((at, k) => (at as Record<string, unknown>)[k], id.logbook);
  if (typeof found !== "string") throw new Error(`no text for logbook.${key}`);
  return found.replace(/\{(\w+)\}/g, (_, k: string) => values[k] ?? `{${k}}`);
};

describe("pressText", () => {
  it("names the source, the move and who pressed", () => {
    const p = { source: "EMERGENCY", action: "open", which: "left", result: "done" };
    expect(pressText(say, p, "Budi")).toBe("Palang Darurat: naik oleh Budi");
  });

  it("says a refused lowering and why, not that it lowered", () => {
    const p = { source: "EMERGENCY", action: "close", result: "LOOP_OCCUPIED" };
    expect(pressText(say, p)).toBe("Palang Darurat: turun ditolak, masih ada kendaraan");
  });

  it("still shows the reason of a press saved before the reason was dropped", () => {
    const p = { source: "EMERGENCY", action: "open", result: "done", reason: "Uji" };
    expect(pressText(say, p, "Budi")).toBe("Palang Darurat: naik (Uji) oleh Budi");
  });

  it("says an end of the hold as such, and a Perangkat press without a reason", () => {
    expect(pressText(say, { source: "EMERGENCY", action: "end_hold", result: "done" })).toBe(
      "Palang Darurat: selesai darurat",
    );
    expect(pressText(say, { source: "PERANGKAT", action: "close", result: "done" }, "Dev")).toBe(
      "Palang dari Perangkat: turun oleh Dev",
    );
  });

  it("gives a plain word for a code this build does not know, never the code", () => {
    const text = pressText(say, { source: "X", action: "spin", result: "NEW_CODE" });
    expect(text).toBe("Palang: digerakkan ditolak, tidak bisa dijalankan");
  });
});

describe("isPress", () => {
  it("is a press by hand only when the row names its source", () => {
    expect(isPress({ source: "EMERGENCY", action: "open" })).toBe(true);
    expect(isPress({ action: "open" })).toBe(false); // the gate's own open of a pass
  });
});
