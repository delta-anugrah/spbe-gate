import { describe, expect, it } from "vitest";

import { MESSAGES } from "../i18n/messages";
import { FAULT_DEVICE, FAULTS, faultKey } from "./device-fault";

type Tree = { [key: string]: string | Tree };

const leaves = (tree: Tree): string[] =>
  Object.values(tree).flatMap((v) => (typeof v === "string" ? [v] : leaves(v)));

describe("device faults", () => {
  it("keeps the edge's codes and reads anything else as FAILED", () => {
    for (const code of FAULTS) expect(faultKey(code)).toBe(code);
    expect(faultKey("ConnectionRefusedError: [Errno 61] Connect call failed")).toBe("FAILED");
    expect(faultKey(null)).toBe("FAILED");
    expect(faultKey("toString")).toBe("FAILED");
  });

  it("every fault and device has a text in every locale", () => {
    const devices = [...new Set(Object.values(FAULT_DEVICE)), "rfid"];
    for (const [locale, messages] of Object.entries(MESSAGES) as [string, Tree][]) {
      const faults = messages.faults as Tree;
      for (const f of [...FAULTS, "retry"]) expect(faults, `${locale}: ${f}`).toHaveProperty([f]);
      for (const d of devices) expect(faults.devices, `${locale}: ${d}`).toHaveProperty([d]);
    }
  });

  it("no text puts an exception or a raw error on screen", () => {
    for (const [locale, messages] of Object.entries(MESSAGES) as [string, Tree][]) {
      const raw = leaves(messages).filter((m) =>
        /\{error\}|errno|Exception|https?:[/]{2}/i.test(m),
      );
      expect({ locale, raw }).toEqual({ locale, raw: [] });
    }
  });
});
