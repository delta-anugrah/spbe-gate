import { ERROR_CODES } from "@spbe-gate/core";
import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { FEATURES } from "../lib/features";
import { MESSAGES } from "./messages";

type Tree = { [key: string]: string | Tree };

function leafKeys(tree: Tree, prefix = ""): string[] {
  return Object.entries(tree).flatMap(([key, value]) =>
    typeof value === "string" ? [`${prefix}${key}`] : leafKeys(value, `${prefix}${key}.`),
  );
}

const locales: [string, Tree][] = Object.entries(MESSAGES);
const SRC_DIR = new URL("..", import.meta.url);
const NAMESPACE_CALL = /(?:useTranslations|getTranslations)\("([\w.]+)"\)/g;
const KEY_CALL = /\bt\("([\w.]+)"\)/g;

function lookup(tree: Tree, path: string): string | Tree | undefined {
  return path.split(".").reduce<string | Tree | undefined>((node, part) => {
    return typeof node === "object" ? node[part] : undefined;
  }, tree);
}

function pageSources(): [string, string][] {
  return readdirSync(fileURLToPath(SRC_DIR), { recursive: true, encoding: "utf8" })
    .filter((file) => file.endsWith(".tsx") && !file.endsWith(".test.tsx"))
    .map((file) => [file, readFileSync(new URL(file, SRC_DIR), "utf8")]);
}

describe("messages", () => {
  it("every locale has the same keys", () => {
    const [first, ...others] = locales;
    const expected = leafKeys(first?.[1] ?? {}).sort();
    expect(expected.length).toBeGreaterThan(0);
    expect(others.length).toBeGreaterThan(0);
    for (const [locale, messages] of others) {
      expect({ locale, keys: leafKeys(messages).sort() }).toEqual({ locale, keys: expected });
    }
  });

  it("every error code has a message", () => {
    for (const [locale, messages] of locales) {
      for (const code of Object.keys(ERROR_CODES)) {
        expect(messages.errors, `${locale}: ${code}`).toHaveProperty([code]);
      }
      expect(messages.errors, locale).toHaveProperty(["generic"]);
    }
  });

  it("every feature has a name (Hak Akses lists them all)", () => {
    for (const [locale, messages] of locales) {
      for (const { code } of FEATURES) {
        expect(messages.features, `${locale}: ${code}`).toHaveProperty([code]);
      }
    }
  });

  it("every key the pages ask for exists in every locale", () => {
    const sources = pageSources();
    expect(sources.length).toBeGreaterThan(0);
    for (const [file, source] of sources) {
      const namespaces = [...source.matchAll(NAMESPACE_CALL)].map((match) => match[1] ?? "");
      for (const [, key = ""] of source.matchAll(KEY_CALL)) {
        for (const [locale, messages] of locales) {
          const found = namespaces.some(
            (ns) => typeof lookup(messages, `${ns}.${key}`) === "string",
          );
          expect(found, `${locale}: ${file} asks for ${key}`).toBe(true);
        }
      }
    }
  });
});
