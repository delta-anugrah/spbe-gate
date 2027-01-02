import { describe, expect, it } from "vitest";

import {
  apdTickSent,
  awaitingNumber,
  cameraNeeded,
  cameraOffered,
  DOC_HOLDS,
  dirClass,
  faceResult,
  faceShown,
  failedChecks,
  holdHint,
  identifying,
  notesMissing,
  platePass,
  stepOf,
  stepsOf,
  unreadTagPlate,
  toneOf,
} from "./steps";

describe("faceResult", () => {
  const face = { reason: "MATCH", score: 0.71, live: 0.93 };
  const crew = { code: "AMT-001", name: "Budi" };

  it("flashes the face check's outcome once it is known, nothing while it runs", () => {
    expect(faceResult({ state: "CHECKLIST", face, crew })).toBe("ok");
    expect(faceResult({ state: "HOLD", face: { ...face, reason: "MISMATCH" }, crew: null })).toBe(
      "bad",
    );
    expect(faceResult({ state: "FACE_CHECK", face, crew })).toBeNull();
    expect(faceResult({ state: "DOC_CHECK", face: null, crew: null })).toBeNull();
  });
});

describe("holdHint", () => {
  const face = { reason: "NOT_LIVE", score: 0.4, live: 0.2, hint: "BRIGHT" };

  it("shows the face check's hint under a face hold only", () => {
    expect(holdHint({ face, crew: null }, "LIVENESS_FAIL")).toBe("BRIGHT");
    expect(holdHint({ face, crew: null }, "CHECKLIST_TIMEOUT")).toBeNull();
    expect(
      holdHint({ face, crew: { code: "AMT-001", name: "Budi" } }, "LICENSE_EXPIRED"),
    ).toBeNull();
  });

  it("shows nothing for an older edge's face without a hint", () => {
    expect(
      holdHint({ face: { reason: "TIMEOUT", score: 0, live: 0 }, crew: null }, "FACE_TIMEOUT"),
    ).toBeNull();
    expect(holdHint({ face: null, crew: null }, "NO_ENROLLED_CREW")).toBeNull();
  });
});

describe("cameraNeeded", () => {
  it("shows the plate camera by itself only while held on who the truck is", () => {
    expect(cameraNeeded({ state: "HOLD", hold: "TAG_CHOICE" })).toBe(true);
    expect(cameraNeeded({ state: "HOLD", hold: "VEHICLE_BLOCKED" })).toBe(false);
    expect(cameraNeeded({ state: "HOLD", hold: "COMPANY_INACTIVE" })).toBe(false);
    expect(cameraNeeded({ state: "HOLD", hold: "FACE_TIMEOUT" })).toBe(false);
    expect(cameraNeeded({ state: "IDENTIFYING", hold: null })).toBe(false);
    expect(cameraNeeded({ state: "CHECKLIST", hold: null })).toBe(false);
  });
});

describe("apdTickSent", () => {
  it("tells the edge of a tick at the checklist only, never of an untick", () => {
    expect(apdTickSent("CHECKLIST", false, true)).toBe(true);
    expect(apdTickSent("CHECKLIST", true, false)).toBe(false);
    expect(apdTickSent("CHECKLIST", true, true)).toBe(false);
    expect(apdTickSent("HOLD", false, true)).toBe(false);
  });
});

const FULL = { doc_check: true, exit_check: true };

describe("stepOf", () => {
  it("lights the step a lane IN is at, the barrier for OPENING and none when idle", () => {
    expect(stepOf({ ...FULL, direction: "IN", state: "FACE_CHECK", hold: null })).toBe(2);
    expect(stepOf({ ...FULL, direction: "IN", state: "OPENING", hold: null })).toBe(3);
    expect(stepOf({ ...FULL, direction: "IN", state: "CHECKLIST", hold: null })).toBe(3);
    expect(stepOf({ ...FULL, direction: "IN", state: "IDLE", hold: null })).toBe(-1);
  });

  it("shows a HOLD at the step it stopped", () => {
    expect(stepOf({ ...FULL, direction: "IN", state: "HOLD", hold: "KIR_EXPIRED" })).toBe(1);
    expect(stepOf({ ...FULL, direction: "IN", state: "HOLD", hold: "LICENSE_EXPIRED" })).toBe(2);
    expect(stepOf({ ...FULL, direction: "IN", state: "HOLD", hold: "CREW_SUBSTITUTE" })).toBe(2);
    expect(stepOf({ ...FULL, direction: "IN", state: "HOLD", hold: "VEHICLE_BLOCKED" })).toBe(0);
    expect(stepOf({ ...FULL, direction: "IN", state: "HOLD", hold: "COMPANY_INACTIVE" })).toBe(0);
    expect(stepOf({ ...FULL, direction: "OUT", state: "HOLD", hold: "NO_OPEN_VISIT" })).toBe(1);
    expect(stepOf({ ...FULL, direction: "OUT", state: "HOLD", hold: "QTY_MISMATCH" })).toBe(2);
    expect(stepOf({ ...FULL, direction: "IN", state: "HOLD", hold: "CHECKLIST_TIMEOUT" })).toBe(3);
  });

  it("shows every document hold at the document step, where the number can be typed again", () => {
    for (const hold of DOC_HOLDS) {
      expect(stepOf({ ...FULL, direction: "IN", state: "HOLD", hold }), hold).toBe(1);
      expect(awaitingNumber({ ...FULL, state: "HOLD", hold }), hold).toBe(true);
    }
    expect(awaitingNumber({ ...FULL, state: "DOC_CHECK", hold: null })).toBe(true);
    expect(awaitingNumber({ ...FULL, state: "HOLD", hold: "KIR_EXPIRED" })).toBe(false);
    expect(awaitingNumber({ ...FULL, doc_check: false, state: "DOC_CHECK", hold: null })).toBe(
      false,
    );
  });
});

describe("stepsOf and stepOf with the optional checks off", () => {
  const GATE_ONLY = { doc_check: false, exit_check: false };

  it("leaves out the document and exit steps", () => {
    expect(stepsOf({ ...GATE_ONLY, direction: "IN" })).toEqual([
      "IDENTIFYING",
      "FACE_CHECK",
      "PASSING",
    ]);
    expect(stepsOf({ ...GATE_ONLY, direction: "OUT" })).toEqual([
      "IDENTIFYING",
      "VISIT_CHECK",
      "PASSING",
    ]);
  });

  it("shows a KIR hold at the identity step, the document step being gone", () => {
    expect(stepOf({ ...GATE_ONLY, direction: "IN", state: "HOLD", hold: "KIR_EXPIRED" })).toBe(0);
    expect(stepOf({ ...GATE_ONLY, direction: "IN", state: "FACE_CHECK", hold: null })).toBe(1);
  });
});

describe("faceShown and identifying", () => {
  it("shows the crew's face on lane IN until the checklist, never on lane OUT", () => {
    expect(faceShown({ direction: "IN", state: "CHECKLIST" })).toBe(true);
    expect(faceShown({ direction: "IN", state: "PASSING" })).toBe(false);
    expect(faceShown({ direction: "OUT", state: "IDENTIFYING" })).toBe(false);
  });

  it("takes a new tag or plate while identifying or held on the vehicle's identity", () => {
    expect(identifying({ state: "IDENTIFYING", hold: null })).toBe(true);
    expect(identifying({ state: "HOLD", hold: "RFID_MISSING" })).toBe(true);
    expect(identifying({ state: "HOLD", hold: "TAG_CHOICE" })).toBe(true);
    expect(identifying({ state: "HOLD", hold: "COMPANY_INACTIVE" })).toBe(true);
    expect(identifying({ state: "HOLD", hold: "DOC_NOT_FOUND" })).toBe(false);
  });
});

describe("toneOf", () => {
  const lane = { ...FULL, doc_check: false, direction: "IN" as const, hold: null, flags: [] };
  const crew = { code: "AMT-008", name: "ABEL" };

  it("reds the document step passed through a failed SPA/LO check, ticks it otherwise", () => {
    const doc = { ...lane, doc_check: true, state: "CHECKLIST" as const, crew };
    expect(toneOf({ ...doc, flags: ["DOC_USED", "OVERRIDE"] }, 1)).toBe("stop");
    expect(toneOf({ ...doc, flags: ["DOC_NOT_FOUND"] }, 1)).toBe("stop"); // warn mode: flagged only
    expect(toneOf({ ...doc, flags: ["KIR_EXPIRED", "OVERRIDE"] }, 1)).toBe("done");
    expect(toneOf({ ...doc, flags: [] }, 1)).toBe("done");
    expect(toneOf({ ...doc, flags: ["DOC_USED", "OVERRIDE"] }, 2)).toBe("done"); // the face step
  });

  it("ticks the face step only when the face matched a crew", () => {
    expect(toneOf({ ...lane, state: "CHECKLIST", crew }, 1)).toBe("done");
    expect(toneOf({ ...lane, state: "CHECKLIST", crew: null }, 1)).toBe("stop");
    expect(toneOf({ ...lane, state: "OPENING", crew: null }, 1)).toBe("stop");
  });

  it("ticks the gate step once the barrier is up, red at a hold", () => {
    expect(toneOf({ ...lane, state: "OPENING", crew }, 2)).toBe("done");
    expect(toneOf({ ...lane, state: "CHECKLIST", crew }, 2)).toBe("now");
    expect(toneOf({ ...lane, state: "HOLD", hold: "FACE_MISMATCH", crew: null }, 1)).toBe("stop");
    expect(toneOf({ ...lane, state: "FACE_CHECK", crew: null }, 2)).toBe("todo");
  });
});

describe("failedChecks", () => {
  it("keeps the failed checks and leaves out the notes", () => {
    const flags = ["FACE_MISMATCH", "OVERRIDE", "RFID_MISSING"];
    expect(failedChecks({ flags })).toEqual(["FACE_MISMATCH", "RFID_MISSING"]);
    expect(failedChecks({ flags: ["OVERRIDE"] })).toEqual([]);
  });

  it("never lists an old plate camera miss, so no note is asked for it", () => {
    expect(failedChecks({ flags: ["ANPR_MISS"] })).toEqual([]);
    expect(notesMissing({ flags: ["ANPR_MISS"] }, true, "")).toBe(false);
  });
});

describe("notesMissing", () => {
  const failed = { flags: ["FACE_MISMATCH", "OVERRIDE"] };

  it("asks for a note before the barrier opens with failed checks", () => {
    expect(notesMissing(failed, true, "")).toBe(true);
    expect(notesMissing(failed, true, "   ")).toBe(true);
    expect(notesMissing(failed, true, "wajah dicek manual")).toBe(false);
  });

  it("keeps the note optional for a clean pass and for a rejection", () => {
    expect(notesMissing({ flags: ["OVERRIDE"] }, true, "")).toBe(false);
    expect(notesMissing(failed, false, "")).toBe(false);
  });
});

describe("dirClass", () => {
  it("colours lane IN and lane OUT apart", () => {
    expect(dirClass("IN")).toBe("dir-in");
    expect(dirClass("OUT")).toBe("dir-out");
  });
});

describe("cameraOffered", () => {
  const vehicle = { id: "v1", plate: "B 1234 XY", type: "AGENT_TRUCK" } as const;
  const waiting = {
    direction: "IN",
    exit_plate_check: false,
    plate: null,
    rfid_epc: null,
    vehicle: null,
  } as const;

  it("offers the camera only while the plate is still unknown", () => {
    expect(cameraOffered(waiting)).toBe(true);
    expect(cameraOffered({ ...waiting, plate: "B 1234 XY" })).toBe(false);
    expect(cameraOffered({ ...waiting, rfid_epc: "E1", vehicle })).toBe(false);
  });

  it("leaves the plate camera out while the tag gives the plate", () => {
    const tagged = { ...waiting, rfid_epc: "E1", plate_by_tag: true };
    expect(platePass(tagged)).toBe(false);
    expect(cameraOffered(tagged)).toBe(false);
    expect(platePass({ ...tagged, direction: "OUT", exit_plate_check: true })).toBe(true);
  });

  it("never offers it at an exit that checks the tag alone", () => {
    expect(cameraOffered({ ...waiting, direction: "OUT" })).toBe(false);
    expect(cameraOffered({ ...waiting, direction: "OUT", exit_plate_check: true })).toBe(true);
  });
});

describe("unreadTagPlate", () => {
  const vehicle = { id: "V1", plate: "B 1234 XY", type: "SKID_TANK" };

  it("shows the tag's vehicle plate only while the camera read none", () => {
    expect(unreadTagPlate({ plate: null, rfid_epc: "E1", vehicle })).toBe("B 1234 XY");
    expect(unreadTagPlate({ plate: "B 1234 XY", rfid_epc: "E1", vehicle })).toBeNull();
    expect(unreadTagPlate({ plate: null, rfid_epc: null, vehicle })).toBeNull();
    expect(unreadTagPlate({ plate: null, rfid_epc: "E1", vehicle: null })).toBeNull();
  });
});
