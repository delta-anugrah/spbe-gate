import { globSync } from "node:fs";
import { defineConfig } from "vitest/config";
import { unitProject } from "./packages/tooling/vitest.mjs";
// react-server resolves server-only to its empty build, as Next does for server code.
const WEB_SERVER_CONDITIONS = ["react-server"];
const WEB_TESTS = ["src/**/*.test.ts", "scripts/**/*.test.ts"];
// A .test.tsx would never run, and react-server (React's server build) could not render it anyway.
const SILENT_WEB_TESTS = globSync("apps/web/**/*.test.tsx", {
  cwd: import.meta.dirname,
  exclude: ["**/node_modules/**"],
});
if (SILENT_WEB_TESTS.length > 0) {
  throw new Error(
    `write web tests as .test.ts (they run under the react-server condition): ${SILENT_WEB_TESTS.join(", ")}`,
  );
}

// Spec 8: thresholds per logic area, tuned during the pilot and never lowered after v1.
const COVERAGE_GATE = { lines: 80, branches: 75 };
const COVERED_AREAS = ["packages/core/src/**", "apps/*/src/modules/**/*.service.ts"];

export default defineConfig({
  test: {
    passWithNoTests: false,
    coverage: {
      provider: "v8",
      include: COVERED_AREAS,
      reporter: ["text-summary", ["text", { skipFull: true }]],
      thresholds: Object.fromEntries(COVERED_AREAS.map((area) => [area, COVERAGE_GATE])),
    },
    projects: [
      unitProject("core", "packages/core"),
      unitProject("web", "apps/web", WEB_TESTS, WEB_SERVER_CONDITIONS),
      unitProject("scripts", ".", ["scripts/**/*.test.ts"]),
      unitProject("tooling", "packages/tooling", ["*.test.mjs"]),
    ],
  },
});
