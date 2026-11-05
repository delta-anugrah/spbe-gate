// managed by project-template: change it upstream
import { defaultServerConditions } from "vite";
import { configDefaults, defineProject } from "vitest/config";

const INTEGRATION_TESTS = "**/*.int.test.ts";
// Workspace packages export their TypeScript source under this condition, so tests never run a stale dist.
export const SOURCE_CONDITION = "workspace-source";
export const SOURCE_RESOLVE = { conditions: [SOURCE_CONDITION, ...defaultServerConditions] };

/** @param {string} name @param {string} root @param {string[]} [include] @param {string[]} [conditions] */
export function unitProject(name, root, include = ["src/**/*.test.ts"], conditions = []) {
  return defineProject({
    ssr: { resolve: { conditions: [...conditions, ...SOURCE_RESOLVE.conditions] } },
    test: {
      name,
      root,
      include,
      exclude: [...configDefaults.exclude, INTEGRATION_TESTS],
      environment: "node",
      allowOnly: false,
    },
  });
}
