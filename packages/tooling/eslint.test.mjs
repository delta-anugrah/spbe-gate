// managed by project-template: change it upstream
import { ESLint, Linter } from "eslint";
import tseslint from "typescript-eslint";
import { describe, expect, it } from "vitest";
import { baseConfig } from "./eslint.mjs";

/** @type {import("eslint").Linter.RulesRecord} */
const rules = {};
for (const entry of baseConfig({ tsconfigRootDir: process.cwd() })) {
  if (!entry.files) Object.assign(rules, entry.rules);
}

describe("baseConfig size and complexity limits", () => {
  it("caps complexity and parameters", () => {
    expect(rules["complexity"]).toEqual(["error", 10]);
    expect(rules["max-params"]).toEqual(["error", 4]);
  });
  it("caps file and function length", () => {
    expect(rules["max-lines"]).toMatchObject(["error", { max: 300 }]);
    expect(rules["max-lines-per-function"]).toMatchObject(["error", { max: 50 }]);
  });
});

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
  const config = await configFor(file);
  const entry = config.rules?.[rule];
  return Array.isArray(entry) ? entry[0] : entry;
}

describe("baseConfig clock and env bans", () => {
  it("bans the system clock outside clock.ts and tests", async () => {
    expect(await severity("apps/api/src/orders.ts", "no-restricted-syntax")).toBe(2);
    expect(await severity("packages/core/src/clock.ts", "no-restricted-syntax")).toBe(0);
    expect(await severity("apps/api/src/orders.test.ts", "no-restricted-syntax")).toBe(0);
  });
  it("allows process.env only in config/load.ts", async () => {
    expect(await severity("apps/api/src/main.ts", "no-restricted-properties")).toBe(2);
    expect(await severity("packages/core/src/config/load.ts", "no-restricted-properties")).toBe(0);
  });
});

describe("baseConfig fetch ban", () => {
  it("bans bare fetch in apps/api except tests", async () => {
    expect(await severity("apps/api/src/x.ts", "no-restricted-globals")).toBe(2);
    expect(await severity("apps/api/src/x.test.ts", "no-restricted-globals")).toBeUndefined();
    expect(
      await severity("packages/core/src/http/client.ts", "no-restricted-globals"),
    ).toBeUndefined();
  });
  it("keeps the process.env ban next to the globalThis.fetch ban in apps/api", async () => {
    const config = await configFor("apps/api/src/x.ts");
    expect(config.rules?.["no-restricted-properties"]).toMatchObject([
      2,
      { object: "process" },
      { object: "globalThis" },
    ]);
  });
});

const MODULE = "apps/api/src/modules/orders";

/** @param {string} file @param {string} source @returns {Promise<string[]>} */
async function layeringErrors(file, source) {
  const config = await configFor(file);
  const entry = config.rules?.["no-restricted-imports"];
  if (entry === undefined) return [];
  const linter = new Linter();
  const messages = linter.verify(
    source,
    [
      {
        files: ["**/*.ts"],
        languageOptions: { parser: tseslint.parser },
        rules: { "no-restricted-imports": entry },
      },
    ],
    file,
  );
  return messages.map((message) => message.message);
}

describe("baseConfig module layering", () => {
  it("route importing a repository is an error", async () => {
    const errors = await layeringErrors(
      `${MODULE}/orders.routes.ts`,
      'import { ordersRepository } from "./orders.repository.js";',
    );
    expect(errors).toHaveLength(1);
    expect(errors[0]).toContain("MAINT-2");
  });

  it("each layer imports only the next one", async () => {
    /** @type {[string, string, number][]} */
    const cases = [
      ["orders.routes.ts", "./orders.controller.js", 0],
      ["orders.routes.ts", "./orders.service.js", 1],
      ["orders.controller.ts", "./orders.service.js", 0],
      ["orders.controller.ts", "./orders.repository.js", 1],
      ["orders.controller.ts", "./orders.routes.js", 1],
      ["orders.service.ts", "./orders.repository.js", 0],
      ["orders.service.ts", "../payments/payments.service.js", 0],
      ["orders.service.ts", "./orders.controller.js", 1],
      ["orders.repository.ts", "./orders.service.js", 1],
    ];
    for (const [file, from, count] of cases) {
      const errors = await layeringErrors(`${MODULE}/${file}`, `import type { X } from "${from}";`);
      expect(errors, `${file} -> ${from}`).toHaveLength(count);
    }
  });

  it("no module imports another module's repository", async () => {
    for (const file of ["orders.service.ts", "orders.constants.ts", "orders.repository.ts"]) {
      const errors = await layeringErrors(
        `${MODULE}/${file}`,
        'import { x } from "../payments/payments.repository.js";',
      );
      expect(errors, file).toHaveLength(1);
    }
  });

  it("leaves tests and code outside modules alone", async () => {
    const source = 'import { x } from "./modules/orders/orders.repository.js";';
    expect(await layeringErrors("apps/api/src/app.ts", source)).toEqual([]);
    expect(
      await layeringErrors(
        `${MODULE}/orders.int.test.ts`,
        'import { x } from "./orders.repository.js";',
      ),
    ).toEqual([]);
  });
});
