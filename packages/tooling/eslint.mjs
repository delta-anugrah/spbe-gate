// managed by project-template: change it upstream
import js from "@eslint/js";
import eslintComments from "@eslint-community/eslint-plugin-eslint-comments";
import tseslint from "typescript-eslint";
import reactHooks from "eslint-plugin-react-hooks";

const MAX_LINES = 300;
const MAX_LINES_PER_FUNCTION = 50;
const MAX_COMPLEXITY = 10;
const MAX_PARAMS = 4;
const TEST_FILES = ["**/*.test.ts", "**/*.test.mjs"];
const CLOCK_FILE = "packages/core/src/clock.ts";
const CONFIG_LOADER_FILE = "packages/core/src/config/load.ts";
const API_FILES = ["apps/api/**/*.ts"];
const FETCH_MESSAGE =
  "call outbound services through createHttpClient from packages/core (SEC-7, PROD-3)";
const MODULE_FILES = "apps/*/src/modules/**/*.ts";
const LAYER_MESSAGE =
  "MAINT-2: a module's layers are routes, controller, service, repository; import only the next one";
// A repository import that is not a sibling (./<name>.repository.js) reaches into another module.
const FOREIGN_REPOSITORY = {
  regex: String.raw`^(?!\./[^/]+$).*\.repository(\.[jt]s)?$`,
  message: "MAINT-2: use another module's service, never its repository",
};
/** The layers each file kind must not import (no skipping a layer, no importing upward). */
const LAYER_BANS = {
  routes: ["service", "repository"],
  controller: ["routes", "repository"],
  service: ["routes", "controller"],
  repository: ["routes", "controller", "service"],
};
const SKIP_BLANK_AND_COMMENTS = { skipBlankLines: true, skipComments: true };

const PROCESS_ENV_BAN = {
  object: "process",
  property: "env",
  message: "read config through packages/core config (PROD-5)",
};

const CLOCK_BANS = [
  {
    selector: "NewExpression[callee.name='Date'][arguments.length=0]",
    message: "inject the Clock from packages/core (DATA-5)",
  },
  {
    selector: "CallExpression[callee.object.name='Date'][callee.property.name='now']",
    message: "inject the Clock from packages/core (DATA-5)",
  },
];
const WEB_FILES = ["apps/web/**/*.ts", "apps/web/**/*.tsx"];
const E2E_FILES = ["e2e/**/*.ts"];
// Spec 8: no skipped or focused tests, and no fixed sleeps; wait for a state instead.
const E2E_BANS = [
  {
    selector: "MemberExpression[property.name=/^(only|skip|fixme)$/]",
    message: "e2e tests are never skipped or focused (spec 8)",
  },
  {
    selector: "CallExpression[callee.property.name='waitForTimeout']",
    message: "wait for a state with expect or a locator, never a fixed time (spec 8)",
  },
];
const INNER_HTML_BAN = {
  selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']",
  message: "render text, never raw HTML (SEC-5)",
};
const LITERAL_TEXT_BAN = {
  selector: String.raw`JSXText[value=/\p{L}/u]`,
  message: 'MAINT-1: put UI text in the next-intl messages and render it with t("key")',
};

/** @type {import("eslint").Linter.RulesRecord} */
const rules = {
  "no-undef": "off",
  "@typescript-eslint/no-explicit-any": "error",
  "@typescript-eslint/ban-ts-comment": "error",
  "@typescript-eslint/no-floating-promises": "error",
  "@typescript-eslint/switch-exhaustiveness-check": "error",
  "@typescript-eslint/consistent-type-imports": "error",
  "no-console": "error",
  "@typescript-eslint/no-magic-numbers": [
    "error",
    {
      ignore: [0, 1, -1],
      ignoreEnums: true,
      ignoreNumericLiteralTypes: true,
      ignoreReadonlyClassProperties: true,
    },
  ],
  "no-restricted-properties": ["error", PROCESS_ENV_BAN],
  "no-restricted-syntax": ["error", ...CLOCK_BANS],
  "@eslint-community/eslint-comments/require-description": "error",
  "max-lines": ["error", { max: MAX_LINES, ...SKIP_BLANK_AND_COMMENTS }],
  "max-lines-per-function": ["error", { max: MAX_LINES_PER_FUNCTION, ...SKIP_BLANK_AND_COMMENTS }],
  complexity: ["error", MAX_COMPLEXITY],
  "max-params": ["error", MAX_PARAMS],
};

/** @param {string[]} layers */
function layerBan(layers) {
  return { regex: String.raw`\.(${layers.join("|")})(\.[jt]s)?$`, message: LAYER_MESSAGE };
}

/** @param {object[]} patterns @returns {import("eslint").Linter.RulesRecord} */
function restrictImports(patterns) {
  return { "no-restricted-imports": ["error", { patterns }] };
}

/** One block per file, since flat config replaces a rule's options instead of merging them. */
function layeringConfig() {
  const layerBlocks = Object.entries(LAYER_BANS).map(([layer, banned]) => ({
    files: [`apps/*/src/modules/**/*.${layer}.ts`],
    ignores: TEST_FILES,
    rules: restrictImports([layerBan(banned), FOREIGN_REPOSITORY]),
  }));
  return [
    { files: [MODULE_FILES], ignores: TEST_FILES, rules: restrictImports([FOREIGN_REPOSITORY]) },
    ...layerBlocks,
  ];
}

/** @returns {import("eslint").Linter.Config[]} React hook rules and the raw HTML and literal text bans for apps/web, and the e2e bans. */
function webConfig() {
  return [
    { ...reactHooks.configs.flat.recommended, files: WEB_FILES },
    {
      files: WEB_FILES,
      ignores: TEST_FILES,
      rules: { "no-restricted-syntax": ["error", ...CLOCK_BANS, INNER_HTML_BAN, LITERAL_TEXT_BAN] },
    },
    {
      files: E2E_FILES,
      rules: {
        "@typescript-eslint/no-magic-numbers": "off",
        "max-lines-per-function": "off",
        "no-restricted-syntax": ["error", ...E2E_BANS],
      },
    },
  ];
}

/** @param {{ tsconfigRootDir: string }} options @returns {import("eslint").Linter.Config[]} */
export function baseConfig({ tsconfigRootDir }) {
  return [
    // Generated files are rewritten by their tools, so lint cannot fix them.
    { ignores: ["**/dist/", "**/coverage/", "**/.next/", "**/next-env.d.ts", "**/*.gen.ts"] },
    // Playwright's traces and report.
    { ignores: ["e2e/.output/"] },
    { linterOptions: { reportUnusedDisableDirectives: "error" } },
    js.configs.recommended,
    ...tseslint.configs.recommendedTypeChecked,
    {
      languageOptions: { parserOptions: { projectService: true, tsconfigRootDir } },
      plugins: { "@eslint-community/eslint-comments": eslintComments },
      rules,
    },
    {
      files: TEST_FILES,
      rules: {
        "@typescript-eslint/no-magic-numbers": "off",
        "max-lines-per-function": "off",
        "no-restricted-syntax": "off",
      },
    },
    { files: [CLOCK_FILE], rules: { "no-restricted-syntax": "off" } },
    { files: [CONFIG_LOADER_FILE], rules: { "no-restricted-properties": "off" } },
    {
      files: API_FILES,
      ignores: TEST_FILES,
      rules: {
        "no-restricted-globals": ["error", { name: "fetch", message: FETCH_MESSAGE }],
        "no-restricted-properties": [
          "error",
          PROCESS_ENV_BAN,
          { object: "globalThis", property: "fetch", message: FETCH_MESSAGE },
        ],
      },
    },
    ...layeringConfig(),
    ...webConfig(),
  ];
}
