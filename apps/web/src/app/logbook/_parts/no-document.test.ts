import { describe, expect, it } from "vitest";

import { noDocumentBy, withNoDocumentBy } from "./no-document";

describe("noDocumentBy", () => {
  it("names who went on without a document, from the step's typed payload", () => {
    const typed = { number: "", user_code: "GK-001" };
    expect(noDocumentBy({ to: "FACE_CHECK", reason: "NO_DOCUMENT", typed })).toBe("GK-001");
  });

  it("is null for any other step, or with nobody recorded", () => {
    const typed = { number: "SPA-1", user_code: "GK-001" };
    expect(noDocumentBy({ to: "HOLD", reason: "DOC_NOT_FOUND", typed })).toBeNull();
    expect(noDocumentBy({ to: "FACE_CHECK", reason: "NO_DOCUMENT", typed: {} })).toBeNull();
    expect(noDocumentBy({ to: "FACE_CHECK", reason: "NO_DOCUMENT" })).toBeNull();
  });

  it("follows the reason text with that staff code", () => {
    const p = { reason: "NO_DOCUMENT", typed: { user_code: "GK-001" } };
    expect(withNoDocumentBy("Tanpa dokumen", p)).toBe("Tanpa dokumen, GK-001");
    expect(withNoDocumentBy("Ditahan", { reason: "RESET" })).toBe("Ditahan");
  });
});
