// managed by project-template: change it upstream
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { beforeEach, describe, expect, it } from "vitest";
import { moveSourceMaps } from "./move-source-maps.mjs";

let staticDir = "";
let mapsDir = "";

function put(root: string, file: string, text = "{}"): void {
  mkdirSync(dirname(join(root, file)), { recursive: true });
  writeFileSync(join(root, file), text);
}

beforeEach(() => {
  const base = mkdtempSync(join(tmpdir(), "move-maps-"));
  staticDir = join(base, "static");
  mapsDir = join(base, ".sourcemaps");
  mkdirSync(staticDir);
});

describe("moveSourceMaps", () => {
  it("moves every map out of the static folder and keeps its relative path", () => {
    put(staticDir, "chunks/a.js.map", "A");
    put(staticDir, "chunks/deep/b.css.map", "B");
    put(staticDir, "chunks/a.js", "js");
    expect(moveSourceMaps(staticDir, mapsDir)).toBe(2);
    expect(readFileSync(join(mapsDir, "chunks/a.js.map"), "utf8")).toBe("A");
    expect(readFileSync(join(mapsDir, "chunks/deep/b.css.map"), "utf8")).toBe("B");
    expect(existsSync(join(staticDir, "chunks/a.js.map"))).toBe(false);
    expect(existsSync(join(staticDir, "chunks/a.js"))).toBe(true);
  });

  it("drops maps of an older build", () => {
    put(mapsDir, "chunks/old.js.map");
    put(staticDir, "chunks/new.js.map");
    moveSourceMaps(staticDir, mapsDir);
    expect(existsSync(join(mapsDir, "chunks/old.js.map"))).toBe(false);
    expect(existsSync(join(mapsDir, "chunks/new.js.map"))).toBe(true);
  });

  it("fails when the static folder is missing", () => {
    expect(() => moveSourceMaps(join(staticDir, "nope"), mapsDir)).toThrow(/build first/);
  });
});
