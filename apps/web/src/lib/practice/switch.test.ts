import { afterEach, describe, expect, it, vi } from "vitest";

import { call } from "../call";
import { play } from "../mjpeg";
import { PRACTICE_PATH, setPractice } from "./switch";

const sent = vi.fn(() => Promise.resolve(Response.json({ real: true })));
const at = (pathname: string) => {
  vi.stubGlobal("window", { location: { pathname } });
  vi.stubGlobal("fetch", sent);
};

afterEach(() => {
  setPractice(null);
  sent.mockClear();
  vi.unstubAllGlobals();
});

describe("the practice page's calls", () => {
  it("are answered in the browser, who is signed in excepted", async () => {
    at(PRACTICE_PATH);
    setPractice({ answer: (path) => Promise.resolve({ path }), picture: () => "<svg/>" });
    expect(await call("/lanes/IN-1/checklist", { method: "POST" })).toEqual({
      path: "/lanes/IN-1/checklist",
    });
    expect(sent).not.toHaveBeenCalled();
    expect(await call("/auth/me")).toEqual({ real: true });
    expect(sent).toHaveBeenCalledTimes(1);
  });

  it("are refused, not sent, while nothing is set to answer them", async () => {
    at(PRACTICE_PATH);
    await expect(call("/lanes/IN-1/checklist", { method: "POST" })).rejects.toThrow("practice");
    expect(sent).not.toHaveBeenCalled();
  });

  it("show drawings in place of the cameras", () => {
    at(PRACTICE_PATH);
    setPractice({ answer: () => Promise.reject(new Error("none")), picture: () => "<svg/>" });
    const shown: Blob[] = [];
    play("/api/v1/lanes/IN-1/plate.mjpg", (p) => shown.push(p))();
    expect(shown.map((p) => p.type)).toEqual(["image/svg+xml"]);
    expect(sent).not.toHaveBeenCalled();
  });
});

describe("every other page", () => {
  it("still asks the edge, even with a practice left set", async () => {
    setPractice({ answer: () => Promise.resolve("practice"), picture: () => "" });
    for (const path of ["/gate-langsung", "/belajar", "/daftar-baru"]) {
      at(path);
      expect(await call("/lanes")).toEqual({ real: true });
    }
  });
});
