// managed by project-template: change it upstream
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type * as FsPromises from "node:fs/promises";
import { readFile } from "node:fs/promises";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { mapStack } from "./map-stack";

vi.mock("node:fs/promises", async (importActual) => {
  const actual = await importActual<typeof FsPromises>();
  return { ...actual, readFile: vi.fn(actual.readFile) };
});

const BASE64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
const SOURCE = "turbopack:///[project]/apps/web/src/app/page.tsx";

function vlq(value: number): string {
  let rest = value < 0 ? (-value << 1) | 1 : value << 1;
  let out = "";
  do {
    let digit = rest & 31;
    rest >>>= 5;
    if (rest > 0) digit |= 32;
    out += BASE64.charAt(digit);
  } while (rest > 0);
  return out;
}

/** A map with one segment: generated column 99 on line 1 points at line 42, column 7 of the source. */
function mapJson(source: string): string {
  const mappings = [99, 0, 41, 6].map(vlq).join("");
  return JSON.stringify({
    version: 3,
    sources: [source],
    sourcesContent: ["x"],
    names: [],
    mappings,
  });
}

function writeMap(mapsDir: string, name: string, source = SOURCE): void {
  mkdirSync(join(mapsDir, "chunks"), { recursive: true });
  writeFileSync(join(mapsDir, "chunks", `${name}.js.map`), mapJson(source));
}

const frame = (path: string, line = 1, column = 100) =>
  `    at run (http://localhost:3001/_next/static/${path}:${line}:${column})`;

let mapsDir = "";
beforeEach(() => {
  const base = mkdtempSync(join(tmpdir(), "maps-"));
  vi.mocked(readFile).mockClear();
  mapsDir = join(base, "maps");
  mkdirSync(mapsDir);
});

describe("mapStack", () => {
  it("maps a minified frame to source file and line", async () => {
    writeMap(mapsDir, "abc");
    const stack = ["TypeError: boom", frame("chunks/abc.js")].join("\n");
    const mapped = await mapStack(stack, mapsDir);
    expect(mapped.at).toBe("apps/web/src/app/page.tsx:42");
    expect(mapped.stack).toBe("TypeError: boom\n    at run (apps/web/src/app/page.tsx:42:7)");
  });

  it("uses the first frame that is not in node_modules for at", async () => {
    writeMap(mapsDir, "lib", "turbopack:///[project]/node_modules/.pnpm/react/index.js");
    writeMap(mapsDir, "abc");
    const stack = ["Error: x", frame("chunks/lib.js"), frame("chunks/abc.js")].join("\n");
    expect((await mapStack(stack, mapsDir)).at).toBe("apps/web/src/app/page.tsx:42");
  });

  it("missing map keeps the raw stack", async () => {
    const stack = [
      "Error: x",
      frame("chunks/none.js"),
      "    at other (https://cdn.test/a.js:3:4)",
    ].join("\n");
    expect(await mapStack(stack, mapsDir)).toEqual({ stack });
  });

  it("keeps the raw frame when no mapping covers the position", async () => {
    writeMap(mapsDir, "abc");
    const stack = ["Error: x", frame("chunks/abc.js", 1, 1)].join("\n");
    expect(await mapStack(stack, mapsDir)).toEqual({ stack });
  });

  it("ignores a path that climbs out of the maps directory", async () => {
    writeFileSync(join(mapsDir, "..", "outside.js.map"), mapJson(SOURCE));
    const stack = ["Error: x", frame("../outside.js"), frame("%2e%2e/outside.js")].join("\n");
    expect(await mapStack(stack, mapsDir)).toEqual({ stack });
  });

  it("reads at most 50 maps for a stack of many frames and leaves the rest raw", async () => {
    const count = 120;
    const frames = Array.from({ length: count }, (_, i) => frame(`chunks/c${i}.js`));
    for (let i = 0; i < count; i += 1) writeMap(mapsDir, `c${i}`);
    const mapped = await mapStack(["Error: x", ...frames].join("\n"), mapsDir);
    expect(vi.mocked(readFile).mock.calls.length).toBeLessThanOrEqual(50);
    const lines = mapped.stack.split("\n");
    expect(lines[10]).toContain("apps/web/src/app/page.tsx:42:7");
    expect(lines[100]).toBe(frames[99]);
  });

  it("reads a map once however many frames use it", async () => {
    writeMap(mapsDir, "abc");
    const frames = Array.from({ length: 30 }, () => frame("chunks/abc.js"));
    await mapStack(["Error: x", ...frames].join("\n"), mapsDir);
    expect(vi.mocked(readFile)).toHaveBeenCalledTimes(1);
  });

  it("keeps the raw stack when the map file is not valid", async () => {
    mkdirSync(join(mapsDir, "chunks"), { recursive: true });
    writeFileSync(join(mapsDir, "chunks", "bad.js.map"), "not json");
    const stack = ["Error: x", frame("chunks/bad.js")].join("\n");
    expect(await mapStack(stack, mapsDir)).toEqual({ stack });
  });
});
