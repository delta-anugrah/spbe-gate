import { defineConfig } from "vitest/config";

import { SOURCE_RESOLVE } from "./packages/tooling/vitest.mjs";

// make test-web-db: the web app SQL on a real Postgres with the edge schema, which make test has not got.
export default defineConfig({
  ssr: { resolve: { conditions: ["react-server", ...SOURCE_RESOLVE.conditions] } },
  test: {
    name: "web-db",
    root: "apps/web",
    include: ["src/**/*.int.test.ts", "scripts/**/*.int.test.ts"],
    environment: "node",
    fileParallelism: false,
    allowOnly: false,
  },
});
