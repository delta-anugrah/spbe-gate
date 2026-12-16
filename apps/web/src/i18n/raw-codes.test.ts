import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { MESSAGES } from "./messages";

type Tree = { [key: string]: string | Tree };

const SRC_DIR = new URL("..", import.meta.url);

// a database code shown as JSX text, `>{d.status}` or a line of its own `{product}`: the screen would read OPEN or LPG_3KG
const RAW = /(?:>|^)[ \t]*\{\s*([\w.?!]*\b(?:status|product|uom|source|type))\s*\}/gm;

// every value a CHECK constraint lets the documents, vehicles and loads hold that a screen may show
const DB_VALUES = [
  "OPEN",
  "IN_USE",
  "CONSUMED",
  "CANCELLED",
  "LPG_BULK",
  "LPG_3KG",
  "LPG_5_5KG",
  "LPG_12KG",
  "LPG_50KG",
  "KG",
  "CYL",
  "CLOUD",
  "GATE",
];

function keyNames(tree: Tree): Set<string> {
  const names = new Set<string>();
  for (const [key, value] of Object.entries(tree)) {
    if (typeof value === "string") names.add(key);
    else for (const name of keyNames(value)) names.add(name);
  }
  return names;
}

function pageSources(): [string, string][] {
  return readdirSync(fileURLToPath(SRC_DIR), { recursive: true, encoding: "utf8" })
    .filter((file) => file.endsWith(".tsx") && !file.endsWith(".test.tsx"))
    .map((file) => [file, readFileSync(new URL(file, SRC_DIR), "utf8")]);
}

describe("raw codes", () => {
  it("no page renders a status, product, unit, source or type code as text", () => {
    const found = pageSources().flatMap(([file, source]) =>
      [...source.matchAll(RAW)].map((m) => `${file}: {${m[1]}}`),
    );
    expect(found).toEqual([]);
  });

  it("every stored code has a label in every locale", () => {
    for (const [locale, messages] of Object.entries(MESSAGES) as [string, Tree][]) {
      const names = keyNames(messages);
      const missing = DB_VALUES.filter((v) => !names.has(v));
      expect({ locale, missing }).toEqual({ locale, missing: [] });
    }
  });
});
