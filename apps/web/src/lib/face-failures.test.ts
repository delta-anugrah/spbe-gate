import { expect, it } from "vitest";

import { whyOf } from "./face-failures";

it("tells the hint only when it says more than the reason", () => {
  expect(whyOf({ reason: "NO_MATCH", hint: "YAW" })).toEqual(["NO_MATCH", "YAW"]);
  expect(whyOf({ reason: "NO_FACE", hint: "NO_FACE" })).toEqual(["NO_FACE"]);
  expect(whyOf({ reason: "NOT_LIVE", hint: null })).toEqual(["NOT_LIVE"]);
});

it("reads a code it does not know as another reason", () => {
  expect(whyOf({ reason: "NEW_CODE", hint: null })).toEqual(["other"]);
});
