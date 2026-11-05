import { baseConfig } from "./packages/tooling/eslint.mjs";

export default [
  // Python virtualenvs and local dev data hold third-party and generated JS, not this repo's code.
  { ignores: ["**/.venv/", ".devdata/", "**/.pgtest/"] },
  ...baseConfig({ tsconfigRootDir: import.meta.dirname }),
];
