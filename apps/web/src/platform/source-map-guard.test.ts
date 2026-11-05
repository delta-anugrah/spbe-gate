// managed by project-template: change it upstream
import { describe, expect, it } from "vitest";
import { isSourceMapPath } from "./source-map-guard";

describe("isSourceMapPath", () => {
  it("matches any path that ends in .map", () => {
    expect(isSourceMapPath("/_next/static/chunks/abc.js.map")).toBe(true);
    expect(isSourceMapPath("/assets/app.css.map")).toBe(true);
    expect(isSourceMapPath("/a.MAP")).toBe(true);
  });

  it("leaves other paths alone", () => {
    expect(isSourceMapPath("/")).toBe(false);
    expect(isSourceMapPath("/client-errors")).toBe(false);
    expect(isSourceMapPath("/maps")).toBe(false);
    expect(isSourceMapPath("/a.map/b")).toBe(false);
  });
});
