// managed by project-template: change it upstream
import { ESLint, Linter } from "eslint";
import tseslint from "typescript-eslint";
import { describe, expect, it } from "vitest";
import { baseConfig } from "./eslint.mjs";

const eslint = new ESLint({
  overrideConfigFile: true,
  overrideConfig: baseConfig({ tsconfigRootDir: process.cwd() }),
});

/** @param {string} file @returns {Promise<import("eslint").Linter.Config>} */
function configFor(file) {
  return eslint.calculateConfigForFile(file);
}

/** @param {string} file @param {string} rule */
async function severity(file, rule) {
  const entry = (await configFor(file)).rules?.[rule];
  return Array.isArray(entry) ? entry[0] : entry;
}

/** @param {string} file @param {string} source @returns {Promise<string[]>} */
async function syntaxErrors(file, source) {
  const config = await configFor(file);
  const entry = config.rules?.["no-restricted-syntax"];
  if (entry === undefined) return [];
  const messages = new Linter().verify(
    source,
    [
      {
        files: ["**/*.ts", "**/*.tsx"],
        languageOptions: { parser: tseslint.parser },
        rules: { "no-restricted-syntax": entry },
      },
    ],
    file,
  );
  return messages.map((message) => message.message);
}

describe("baseConfig web rules", () => {
  it("bans dangerouslySetInnerHTML in apps/web", async () => {
    const source = "export const A = () => <div dangerouslySetInnerHTML={{ __html: x }} />;";
    const errors = await syntaxErrors("apps/web/src/app/page.tsx", source);
    expect(errors).toHaveLength(1);
    expect(errors[0]).toContain("SEC-5");
  });

  it("bans literal UI text in apps/web JSX and allows translated text", async () => {
    const file = "apps/web/src/app/page.tsx";
    for (const source of [
      "export const A = () => <p>Hello</p>;",
      "export const A = () => <p>Привет</p>;",
    ]) {
      const errors = await syntaxErrors(file, source);
      expect(errors, source).toHaveLength(1);
      expect(errors[0]).toContain("MAINT-1");
    }
    const translated = 'export const A = () => <p>{t("home.title")} · {count}</p>;';
    expect(await syntaxErrors(file, translated)).toEqual([]);
  });

  it("keeps the clock bans in apps/web", async () => {
    const errors = await syntaxErrors("apps/web/src/app/page.tsx", "const t = Date.now();");
    expect(errors).toHaveLength(1);
    expect(errors[0]).toContain("DATA-5");
  });

  it("bans skipped, focused and fixed-sleep tests in e2e", async () => {
    const file = "e2e/home.spec.ts";
    for (const source of ["test.only('a', f);", "test.describe.skip('a', f);", "test.fixme();"]) {
      expect(await syntaxErrors(file, source), source).toEqual([
        "e2e tests are never skipped or focused (spec 8)",
      ]);
    }
    const sleep = await syntaxErrors(file, "await page.waitForTimeout(500);");
    expect(sleep).toHaveLength(1);
    expect(sleep[0]).toContain("never a fixed time");
    expect(await syntaxErrors(file, "await expect(page).toHaveTitle('x');")).toEqual([]);
  });

  it("turns on the react-hooks rules in apps/web only", async () => {
    const rule = "react-hooks/rules-of-hooks";
    expect(await severity("apps/web/src/app/page.tsx", rule)).toBe(2);
    expect(await severity("apps/api/src/main.ts", rule)).toBeUndefined();
  });
});
