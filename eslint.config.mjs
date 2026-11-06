import { baseConfig } from "./packages/tooling/eslint.mjs";

export default [
  // Python virtualenvs, local dev data and the remember plugin's scratch files are not this repo's code.
  { ignores: ["**/.venv/", ".devdata/", "**/.pgtest/", ".remember/"] },
  ...baseConfig({ tsconfigRootDir: import.meta.dirname }),
];
