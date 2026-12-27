import { afterEach, expect, it, vi } from "vitest";

import { clipUrl } from "./clip-url";

afterEach(() => vi.unstubAllGlobals());

it("asks for the clips again only when the app's version changes", () => {
  expect(clipUrl("eja_a")).toBe("/suara/eja_a.mp3");
  vi.stubGlobal("document", { documentElement: { dataset: { version: "0.1.50" } } });
  expect(clipUrl("eja_a")).toBe("/suara/eja_a.mp3?v=0.1.50");
});
